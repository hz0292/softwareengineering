"""注册与账号申请服务。

顾客可以自助注册；商家、骑手需要提交申请，管理员创建账号也必须由
另一名管理员审批，避免单个管理员直接扩权。
"""

from __future__ import annotations

import re

from backend.data.account_request_repo import AccountRequestRepository
from backend.data.catalog_repo import CategoryRepository, StoreRepository
from backend.data.database import Database
from backend.data.user_repo import UserRepository
from backend.services.audit_service import AuditService
from backend.services.notification_service import NotificationService
from shared.domain.enums import (
    AccountRequestSource,
    AccountRequestStatus,
    BusinessStatus,
    UserRole,
)
from shared.domain.exceptions import (
    ConcurrentUpdateError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from shared.domain.ids import (
    new_account_request_id,
    new_category_id,
    new_store_id,
    new_user_id,
)
from shared.domain.models import AccountRequest, Category, Store, User, now
from shared.domain.security import hash_password

_ACCOUNT_PATTERN = re.compile(r"^[a-z0-9_]{4,20}$")
_PHONE_PATTERN = re.compile(r"^1\d{10}$")
_PUBLIC_ROLES = (UserRole.MERCHANT, UserRole.COURIER)


class RegistrationService:
    """顾客注册、商家/骑手申请与管理员审批。"""

    def __init__(
        self,
        db: Database,
        users: UserRepository,
        stores: StoreRepository,
        categories: CategoryRepository,
        requests: AccountRequestRepository,
        audit: AuditService,
        notifications: NotificationService,
    ) -> None:
        self.db = db
        self.users = users
        self.stores = stores
        self.categories = categories
        self.requests = requests
        self.audit = audit
        self.notifications = notifications

    # ---------- 公开注册 ----------

    def register_customer(
        self, account: str, password: str, name: str, phone: str
    ) -> User:
        """顾客自助注册，立即生效。"""
        account, name, phone = self._validate_profile(account, password, name, phone)
        with self.db.transaction():
            self._ensure_available(account)
            user = self._create_user(
                account, name, phone, UserRole.CUSTOMER, hash_password(password)
            )
            self.audit.log(None, account, "顾客注册", "成功")
            return user

    def apply_account(
        self,
        account: str,
        password: str,
        name: str,
        phone: str,
        role: str | UserRole,
    ) -> AccountRequest:
        """商家或骑手提交入驻申请，等待管理员审批。"""
        role = self._parse_role(role)
        if role not in _PUBLIC_ROLES:
            raise ValidationError("该角色需要由平台管理员创建")
        account, name, phone = self._validate_profile(account, password, name, phone)
        return self._submit_request(
            account, password, name, phone, role, AccountRequestSource.PUBLIC, None
        )

    # ---------- 管理员创建与审批 ----------

    def request_admin_account(
        self,
        admin: User,
        account: str,
        password: str,
        name: str,
        phone: str,
    ) -> AccountRequest:
        """申请创建管理员账号，必须由另一位管理员审批。"""
        self._require_admin(admin)
        account, name, phone = self._validate_profile(account, password, name, phone)
        return self._submit_request(
            account,
            password,
            name,
            phone,
            UserRole.ADMIN,
            AccountRequestSource.ADMIN,
            admin,
        )

    def list_requests(
        self,
        admin: User,
        status: str | AccountRequestStatus | None = None,
    ) -> list[AccountRequest]:
        self._require_admin(admin)
        parsed = None
        if status is not None:
            try:
                parsed = AccountRequestStatus.from_value(str(status))
            except ValueError as exc:
                raise ValidationError("无效的申请状态") from exc
        return self.requests.list_all(parsed)

    def approve_request(self, admin: User, request_id: str, note: str = "") -> User:
        """审批通过申请并创建账号；管理员不能审批自己提交的管理员申请。"""
        self._require_admin(admin)
        request = self._get_pending(request_id)
        if (
            request.source is AccountRequestSource.ADMIN
            and request.requester_id == admin.user_id
        ):
            raise PermissionDeniedError(
                "不能审批自己提交的管理员账号申请，请由另一位管理员操作"
            )
        if self.users.get_by_account(request.account) is not None:
            raise ValidationError("该账号已被注册，无法重复创建")
        with self.db.transaction():
            if not self.requests.mark_reviewed(
                request_id,
                AccountRequestStatus.APPROVED,
                admin.user_id,
                admin.name,
                note.strip(),
            ):
                raise ConcurrentUpdateError("申请已被其他管理员处理")
            user = self._create_user(
                request.account,
                request.name,
                request.phone,
                request.role,
                request.password_hash,
            )
            self.audit.log(
                admin,
                request.account,
                "通过账号申请",
                "成功",
                f"角色：{request.role.value}",
            )
            if request.requester_id:
                self.notifications.notify(
                    request.requester_id,
                    "账号申请已通过",
                    f"账号 {request.account} 已创建，角色：{request.role.value}。",
                )
            return user

    def reject_request(
        self, admin: User, request_id: str, note: str
    ) -> AccountRequest:
        """拒绝申请并记录原因。"""
        self._require_admin(admin)
        if not note.strip():
            raise ValidationError("请填写拒绝原因")
        request = self._get_pending(request_id)
        with self.db.transaction():
            if not self.requests.mark_reviewed(
                request_id,
                AccountRequestStatus.REJECTED,
                admin.user_id,
                admin.name,
                note.strip(),
            ):
                raise ConcurrentUpdateError("申请已被其他管理员处理")
            self.audit.log(
                admin, request.account, "拒绝账号申请", "成功", note.strip()
            )
            if request.requester_id:
                self.notifications.notify(
                    request.requester_id,
                    "账号申请被拒绝",
                    f"账号 {request.account} 的申请被拒绝：{note.strip()}",
                )
        updated = self.requests.get(request_id)
        return updated or request

    # ---------- 内部工具 ----------

    def _submit_request(
        self,
        account: str,
        password: str,
        name: str,
        phone: str,
        role: UserRole,
        source: AccountRequestSource,
        requester: User | None,
    ) -> AccountRequest:
        with self.db.transaction():
            self._ensure_available(account)
            request = AccountRequest(
                request_id=new_account_request_id(),
                account=account,
                name=name,
                phone=phone,
                role=role,
                source=source,
                status=AccountRequestStatus.PENDING,
                created_at=now(),
                requester_id=requester.user_id if requester else None,
                requester_name=requester.name if requester else "",
                password_hash=hash_password(password),
            )
            self.requests.add(request)
            return request

    def _create_user(
        self,
        account: str,
        name: str,
        phone: str,
        role: UserRole,
        password_hash: str,
    ) -> User:
        user = User(
            user_id=new_user_id(),
            account=account,
            name=name,
            phone=phone,
            role=role,
            password_hash=password_hash,
            created_at=now(),
        )
        self.users.add(user)
        if role is UserRole.MERCHANT:
            self._create_default_store(user)
        return user

    def _create_default_store(self, merchant: User) -> None:
        """新商家自动获得一家待完善的店铺和默认分类，登录后即可维护。"""
        store = Store(
            store_id=new_store_id(),
            merchant_id=merchant.user_id,
            name=f"{merchant.name}的店铺",
            business_hours="09:00-21:00",
            contact=merchant.phone,
            status=BusinessStatus.OPEN,
            sales=0,
            address="待完善",
            region_code="朝阳区",
            longitude=116.3975,
            latitude=39.9088,
            description="新入驻商家，请在店铺信息中完善资料。",
        )
        self.stores.add(store)
        self.categories.add(
            Category(
                category_id=new_category_id(),
                store_id=store.store_id,
                name="默认分类",
                sort_order=1,
            )
        )

    def _ensure_available(self, account: str) -> None:
        if self.users.get_by_account(account) is not None:
            raise ValidationError("该账号已被注册")
        if self.requests.find_pending_by_account(account) is not None:
            raise ValidationError("该账号已有待审批的申请")

    def _get_pending(self, request_id: str) -> AccountRequest:
        request = self.requests.get(request_id)
        if request is None:
            raise NotFoundError("账号申请不存在")
        if request.status is not AccountRequestStatus.PENDING:
            raise ValidationError("该申请已处理，不能重复操作")
        return request

    @staticmethod
    def _validate_profile(
        account: str, password: str, name: str, phone: str
    ) -> tuple[str, str, str]:
        account = account.strip().lower()
        if not _ACCOUNT_PATTERN.match(account):
            raise ValidationError("账号需为 4-20 位小写字母、数字或下划线")
        if not 6 <= len(password) <= 32:
            raise ValidationError("密码长度需为 6-32 位")
        name = name.strip()
        if not name:
            raise ValidationError("请填写姓名")
        if len(name) > 20:
            raise ValidationError("姓名不能超过 20 个字")
        phone = phone.strip()
        if not _PHONE_PATTERN.match(phone):
            raise ValidationError("请输入 11 位手机号")
        return account, name, phone

    @staticmethod
    def _parse_role(role: str | UserRole) -> UserRole:
        if isinstance(role, UserRole):
            return role
        try:
            return UserRole.from_value(str(role))
        except ValueError as exc:
            raise ValidationError("请选择有效的账号角色") from exc

    @staticmethod
    def _require_admin(user: User) -> None:
        if user.role is not UserRole.ADMIN:
            raise PermissionDeniedError("需要平台管理员角色")
