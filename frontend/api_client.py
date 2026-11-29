"""Python 版 HTTP 客户端（测试与脚本使用）。

它把服务调用转成 HTTP 请求，并把响应还原成共享领域对象，
使测试代码可以直接断言 ``order.status`` 这类强类型属性。
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from shared.domain import exceptions
from shared.domain.enums import UserRole
from shared.domain.exceptions import (
    AuthenticationError,
    BackendUnavailableError,
    DomainError,
)
from shared.domain.models import User
from shared.wire import decode, encode_argument

_ERROR_TYPES: dict[str, type[Exception]] = {
    name: value
    for name, value in vars(exceptions).items()
    if isinstance(value, type) and issubclass(value, Exception)
}


class ApiClient:
    """后端 API 的同步客户端。"""

    def __init__(self, base_url: str = "http://127.0.0.1:8765") -> None:
        self.base_url = base_url.rstrip("/")
        self.token: str | None = None
        self.user: User | None = None
        self.auth = _RemoteAuth(self)
        self.account = _RpcFacade(self, "account")
        self.catalog = _RpcFacade(self, "catalog")
        self.cart = _RpcFacade(self, "cart")
        self.order = _RpcFacade(self, "order")
        self.delivery = _RpcFacade(self, "delivery")
        self.admin = _RpcFacade(self, "admin")
        self.stats = _RpcFacade(self, "stats")
        self.registration = _RpcFacade(self, "registration")
        self.approval = _RpcFacade(self, "approval")
        self.users = _RpcFacade(self, "users")
        self.dishes = _RpcFacade(self, "dishes")
        self.orders = _RpcFacade(self, "orders")

    # ---------- 会话 ----------

    def login(self, account: str, password: str, role: UserRole) -> User:
        payload = self._request(
            "POST",
            "/api/login",
            {"account": account, "password": password, "role": role.value},
            authenticated=False,
        )
        self.token = str(payload["token"])
        user = decode(payload["user"])
        if not isinstance(user, User):
            raise DomainError("登录响应格式错误")
        self.user = user
        return user

    def logout(self) -> None:
        if not self.token:
            return
        try:
            self._request("POST", "/api/logout", {}, authenticated=True)
        finally:
            self.token = None
            self.user = None

    def close(self) -> None:
        """关闭客户端会话；后端进程由启动器负责关闭。"""
        try:
            self.logout()
        except DomainError:
            pass

    def health(self) -> bool:
        try:
            payload = self._request(
                "GET", "/api/health", None, authenticated=False
            )
        except DomainError:
            return False
        return payload.get("status") == "ok"

    # ---------- RPC ----------

    def rpc(self, service: str, method: str, *args: Any, **kwargs: Any) -> Any:
        payload = {
            "service": service,
            "method": method,
            "args": [encode_argument(item) for item in args],
            "kwargs": {key: encode_argument(item) for key, item in kwargs.items()},
        }
        response = self._request("POST", "/api/rpc", payload, authenticated=True)
        return decode(response.get("result"))

    def _request(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None,
        *,
        authenticated: bool,
    ) -> dict[str, Any]:
        data = None
        headers = {"Accept": "application/json"}
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
        if authenticated:
            if not self.token:
                raise AuthenticationError("请先登录")
            headers["Authorization"] = f"Bearer {self.token}"
        request = urllib.request.Request(
            f"{self.base_url}{path}",
            data=data,
            headers=headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                body = response.read().decode("utf-8")
        except urllib.error.HTTPError as error:
            self._raise_http_error(error)
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise BackendUnavailableError(
                f"无法连接后端服务 {self.base_url}，请先启动后端。"
            ) from error
        try:
            result = json.loads(body)
        except json.JSONDecodeError as error:
            raise DomainError("后端返回了无法解析的数据") from error
        if not isinstance(result, dict):
            raise DomainError("后端响应格式错误")
        return result

    @staticmethod
    def _raise_http_error(error: urllib.error.HTTPError) -> None:
        try:
            body = error.read().decode("utf-8")
            payload = json.loads(body)
        except Exception:
            payload = {}
        message = str(payload.get("error") or f"请求失败（HTTP {error.code}）")
        type_name = str(payload.get("type", ""))
        error_type = _ERROR_TYPES.get(type_name)
        if error.code == 401:
            raise AuthenticationError(message) from error
        if error_type is not None and issubclass(error_type, DomainError):
            raise error_type(message) from error
        raise DomainError(message) from error


class _RpcFacade:
    """把属性访问转换为 RPC 调用，保持与后端服务相同的调用形式。"""

    def __init__(self, client: ApiClient, service: str) -> None:
        self._client = client
        self._service = service

    def __getattr__(self, method: str) -> Any:
        if method.startswith("_"):
            raise AttributeError(method)

        def call(*args: Any, **kwargs: Any) -> Any:
            return self._client.rpc(self._service, method, *args, **kwargs)

        return call


class _RemoteAuth(_RpcFacade):
    """登录需要保存令牌，其余认证方法走通用 RPC。"""

    def __init__(self, client: ApiClient) -> None:
        super().__init__(client, "auth")

    def login(self, account: str, password: str, role: UserRole) -> User:
        return self._client.login(account, password, role)
