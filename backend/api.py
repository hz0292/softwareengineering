"""后端 JSON-RPC 接口。

前端只通过 HTTP 调用这里暴露的白名单方法，不直接访问数据库或服务对象。
参数中的当前登录用户由后端根据令牌注入，避免客户端伪造身份。
"""

from __future__ import annotations

import inspect
import logging
import secrets
import threading
import time
from typing import Any

from backend.services.container import ServiceContainer
from shared.domain.enums import UserRole
from shared.domain.exceptions import (
    AuthenticationError,
    ConcurrentUpdateError,
    DomainError,
    InvalidTransitionError,
    NotFoundError,
    PaymentError,
    PermissionDeniedError,
    ValidationError,
)
from shared.domain.models import User
from shared.wire import decode, encode

AUTH_USER = object()

# 登录令牌有效期：超过该秒数后必须重新登录，避免令牌永久有效。
SESSION_TTL_SECONDS = 12 * 60 * 60

_LOGGER = logging.getLogger(__name__)

_SERVICES = (
    "auth",
    "account",
    "catalog",
    "cart",
    "order",
    "delivery",
    "admin",
    "stats",
    "registration",
    "approval",
)
_REPOSITORIES = ("users", "dishes", "orders")

_SERVICE_METHODS = {
    "auth": {"change_password"},
    "account": {
        "list_addresses",
        "get",
        "default_address",
        "add_address",
        "update_address",
        "delete_address",
        "set_default",
    },
    "catalog": {
        "list_stores",
        "get_store",
        "list_categories",
        "search_dishes",
        "get_dish",
        "merchant_store",
        "merchant_stores",
        "get_owned_store",
        "set_business_status",
        "list_ranges",
        "add_range",
        "delete_range",
        "create_category",
        "list_merchant_dishes",
        "save_dish",
        "delete_dish",
        "set_dish_shelf",
        "set_dish_sold_out",
        "list_couriers",
    },
    "cart": {
        "list_carts",
        "get_cart",
        "lines",
        "add_dish",
        "set_quantity",
        "remove_item",
        "clear",
        "quote",
    },
    "order": {
        "place_order",
        "pay_order",
        "accept_order",
        "reject_order",
        "mark_ready",
        "cancel_order",
        "timeout_unaccepted_orders",
        "get_detail",
        "list_customer_orders",
        "list_store_orders",
        "search_orders",
        "list_status_changes",
        "counts_for_store",
    },
    "delivery": {
        "board",
        "my_tasks",
        "grab",
        "accept_assignment",
        "pickup",
        "deliver",
        "fail",
        "list_areas",
        "open_count",
    },
    "admin": {
        "list_stores",
        "list_dishes",
        "supervise_store",
        "supervise_dish",
        "list_logs",
        "list_users",
        "deactivate_user",
        "reactivate_user",
    },
    "stats": {"summary", "default_range"},
    "registration": {
        "list_requests",
        "create_admin_account",
        "approve_request",
        "reject_request",
    },
    "approval": {
        "submit_store_change",
        "submit_courier_change",
        "store_pending",
        "courier_pending",
        "current_profile",
        "list_requests",
        "approve_request",
        "reject_request",
    },
}
_REPOSITORY_METHODS = {
    "users": {"get"},
    "dishes": {"count_by_store"},
    "orders": {"count_items"},
}

_USER_ARG_NAMES = {"customer", "merchant", "operator", "viewer", "courier", "admin"}
_ID_ARG_NAMES = {"customer_id", "merchant_id"}

_CATALOG_MERCHANT_METHODS = {
    "merchant_store",
    "merchant_stores",
    "get_owned_store",
    "set_business_status",
    "add_range",
    "delete_range",
    "create_category",
    "list_merchant_dishes",
    "save_dish",
    "delete_dish",
    "set_dish_shelf",
    "set_dish_sold_out",
}
_CATALOG_STAFF_METHODS = {"list_couriers"}


class ApiError(Exception):
    """携带 HTTP 状态码的接口异常。"""

    def __init__(self, status: int, error_type: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.error_type = error_type
        self.message = message


class RpcRouter:
    """处理登录、认证与白名单 RPC。"""

    def __init__(self, container: ServiceContainer) -> None:
        self.container = container
        # 令牌 -> (用户 ID, 签发时间)；签发时间使用单调时钟，避免系统时间回拨
        self._tokens: dict[str, tuple[str, float]] = {}
        self._lock = threading.Lock()
        self._services = {name: getattr(container, name) for name in _SERVICES}
        self._repositories = {name: getattr(container, name) for name in _REPOSITORIES}

    # ---------- HTTP 入口 ----------

    def handle(
        self,
        method: str,
        path: str,
        headers: dict[str, str],
        payload: dict[str, Any] | None,
    ) -> dict[str, Any]:
        """返回统一结构的 JSON 响应。"""
        if method == "GET" and path == "/api/health":
            return {"status": "ok"}
        if method == "POST" and path == "/api/login":
            return self._login(payload or {})
        if method == "POST" and path == "/api/register":
            return self._register(payload or {})
        if method == "POST" and path == "/api/apply":
            return self._apply(payload or {})
        if method == "POST" and path == "/api/logout":
            self._logout(headers)
            return {"status": "ok"}
        if method == "POST" and path == "/api/rpc":
            return self._rpc(headers, payload or {})
        raise ApiError(404, "NotFoundError", "接口不存在")

    # ---------- 登录会话 ----------

    def _login(self, payload: dict[str, Any]) -> dict[str, Any]:
        account = str(payload.get("account", "")).strip()
        password = str(payload.get("password", ""))
        role_value = str(payload.get("role", ""))
        try:
            role = UserRole.from_value(role_value)
        except ValueError as exc:
            raise ApiError(400, "ValidationError", "请选择有效的登录角色") from exc
        try:
            with self._lock:
                user = self.container.auth.login(account, password, role)
                token = self._issue_token(user)
        except DomainError as exc:
            raise _api_error(exc) from exc
        return {"token": token, "user": encode(user)}

    def _register(self, payload: dict[str, Any]) -> dict[str, Any]:
        """顾客自助注册，成功后直接返回登录令牌。"""
        try:
            with self._lock:
                user = self.container.registration.register_customer(
                    str(payload.get("account", "")),
                    str(payload.get("password", "")),
                    str(payload.get("name", "")),
                    str(payload.get("phone", "")),
                )
                token = self._issue_token(user)
        except DomainError as exc:
            raise _api_error(exc) from exc
        return {"token": token, "user": encode(user)}

    def _apply(self, payload: dict[str, Any]) -> dict[str, Any]:
        """商家或骑手提交入驻申请，返回待审批记录。"""
        try:
            with self._lock:
                request = self.container.registration.apply_account(
                    str(payload.get("account", "")),
                    str(payload.get("password", "")),
                    str(payload.get("name", "")),
                    str(payload.get("phone", "")),
                    str(payload.get("role", "")),
                )
        except DomainError as exc:
            raise _api_error(exc) from exc
        return {"status": "pending", "request": encode(request)}

    def _issue_token(self, user: User) -> str:
        """调用方需持有 ``self._lock``；同一账号只保留最新一次登录的会话。"""
        for token, (user_id, _issued_at) in list(self._tokens.items()):
            if user_id == user.user_id:
                self._tokens.pop(token, None)
        token = secrets.token_urlsafe(32)
        self._tokens[token] = (user.user_id, time.monotonic())
        return token

    def _logout(self, headers: dict[str, str]) -> None:
        token = _bearer_token(headers)
        if not token:
            return
        with self._lock:
            self._tokens.pop(token, None)

    def _user_for_headers(self, headers: dict[str, str]) -> User:
        token = _bearer_token(headers)
        if not token:
            raise ApiError(401, "AuthenticationError", "请先登录")
        with self._lock:
            entry = self._tokens.get(token)
            if entry is None:
                raise ApiError(401, "AuthenticationError", "登录状态已失效，请重新登录")
            user_id, issued_at = entry
            if time.monotonic() - issued_at > SESSION_TTL_SECONDS:
                self._tokens.pop(token, None)
                raise ApiError(401, "AuthenticationError", "登录已过期，请重新登录")
            user = self.container.users.get(user_id)
        if user is None:
            raise ApiError(401, "AuthenticationError", "登录账号不存在")
        if not user.is_active:
            raise ApiError(401, "AuthenticationError", "该账号已注销")
        return user

    # ---------- RPC ----------

    def _rpc(self, headers: dict[str, str], payload: dict[str, Any]) -> dict[str, Any]:
        user = self._user_for_headers(headers)
        service_name = str(payload.get("service", ""))
        method_name = str(payload.get("method", ""))
        if service_name not in self._services and service_name not in self._repositories:
            raise ApiError(404, "NotFoundError", "未知服务")
        allowed = _REPOSITORY_METHODS if service_name in self._repositories else _SERVICE_METHODS
        if method_name not in allowed.get(service_name, set()):
            raise ApiError(403, "PermissionDeniedError", "该方法未对客户端开放")
        target = self._services.get(service_name) or self._repositories.get(service_name)
        if method_name.startswith("_"):
            raise ApiError(403, "PermissionDeniedError", "该方法不允许远程调用")
        method = getattr(target, method_name, None)
        if not callable(method):
            raise ApiError(404, "NotFoundError", "未知方法")
        self._check_role(service_name, method_name, user)
        raw_args = payload.get("args", [])
        raw_kwargs = payload.get("kwargs", {})
        if not isinstance(raw_args, list) or not isinstance(raw_kwargs, dict):
            raise ApiError(400, "ValidationError", "参数格式不正确")
        try:
            args = _decode_value(raw_args, user)
            kwargs = _decode_value(raw_kwargs, user)
        except DomainError as exc:
            raise _api_error(exc) from exc
        args, kwargs = self._inject_identity(method, args, kwargs, user)
        try:
            with self._lock:
                result = method(*args, **kwargs)
        except DomainError as exc:
            raise _api_error(exc) from exc
        except Exception as exc:  # pragma: no cover - 防御性兜底
            # 内部异常只写服务端日志，响应体不暴露堆栈或数据库细节
            _LOGGER.exception("调用 %s.%s 时发生未处理异常", service_name, method_name)
            raise ApiError(500, "ServerError", "服务器内部错误，请稍后重试") from exc
        return {"result": encode(result)}

    def _check_role(self, service_name: str, method_name: str, user: User) -> None:
        role = user.role
        if service_name in ("account", "cart"):
            require = role is UserRole.CUSTOMER
        elif service_name == "admin":
            require = role is UserRole.ADMIN
        elif service_name == "delivery":
            require = role is UserRole.COURIER
        elif service_name == "stats":
            require = method_name == "default_range" or role is UserRole.ADMIN
        elif service_name == "registration":
            require = role is UserRole.ADMIN
        elif service_name == "approval":
            require = True  # 具体权限由 ApprovalService 校验
        elif service_name == "users":
            require = role is UserRole.ADMIN
        elif service_name == "dishes":
            require = role in (UserRole.MERCHANT, UserRole.ADMIN)
        elif service_name == "catalog":
            if method_name in _CATALOG_MERCHANT_METHODS:
                require = role is UserRole.MERCHANT
            elif method_name in _CATALOG_STAFF_METHODS:
                require = role in (UserRole.MERCHANT, UserRole.ADMIN)
            else:
                require = True
        elif service_name == "order":
            require = True  # 具体权限由 OrderService 校验
        elif service_name == "auth":
            require = True
        else:
            require = True
        if not require:
            raise ApiError(403, "PermissionDeniedError", "当前角色无权调用该接口")

    @staticmethod
    def _inject_identity(
        method: Any,
        args: list[Any],
        kwargs: dict[str, Any],
        user: User,
    ) -> tuple[list[Any], dict[str, Any]]:
        """把客户端传来的用户占位符替换为真实登录用户。"""
        args = [_replace_auth_user(item, user) for item in args]
        kwargs = {key: _replace_auth_user(item, user) for key, item in kwargs.items()}
        parameters = [
            item
            for item in inspect.signature(method).parameters.values()
            if item.kind
            in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
        ]
        for index, parameter in enumerate(parameters):
            if parameter.name not in _ID_ARG_NAMES:
                continue
            if index < len(args):
                args[index] = user.user_id
            elif parameter.name in kwargs:
                kwargs[parameter.name] = user.user_id
        if parameters and parameters[0].name in _USER_ARG_NAMES and not args:
            args.insert(0, user)
        return args, kwargs


def _bearer_token(headers: dict[str, str]) -> str:
    for key, value in headers.items():
        if key.lower() == "authorization" and value.startswith("Bearer "):
            return value[7:].strip()
    return ""


def _decode_value(value: Any, user: User) -> Any:
    if isinstance(value, list):
        return [_decode_value(item, user) for item in value]
    if isinstance(value, dict):
        if value.get("__user__") is True:
            return AUTH_USER
        return decode(value)
    return value


def _replace_auth_user(value: Any, user: User) -> Any:
    if value is AUTH_USER:
        return user
    if isinstance(value, list):
        return [_replace_auth_user(item, user) for item in value]
    if isinstance(value, dict):
        return {key: _replace_auth_user(item, user) for key, item in value.items()}
    return value


def _api_error(error: DomainError) -> ApiError:
    if isinstance(error, PermissionDeniedError):
        return ApiError(403, type(error).__name__, str(error))
    if isinstance(error, NotFoundError):
        return ApiError(404, type(error).__name__, str(error))
    if isinstance(error, (ConcurrentUpdateError, InvalidTransitionError)):
        return ApiError(409, type(error).__name__, str(error))
    if isinstance(error, ValidationError):
        return ApiError(400, type(error).__name__, str(error))
    if isinstance(error, (AuthenticationError,)):
        return ApiError(401, type(error).__name__, str(error))
    if isinstance(error, PaymentError):
        return ApiError(400, type(error).__name__, str(error))
    return ApiError(400, type(error).__name__, str(error))
