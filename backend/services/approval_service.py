"""资料变更审核服务。

商家修改店铺档案、骑手修改个人资料时都不直接落库，而是生成一条
「资料变更申请」；平台管理员通过后才写回正式档案。店铺的所在地变更
在通过时还会同步到该店全部配送范围，避免两处片区不一致。
"""

from __future__ import annotations

import re

from backend.data.catalog_repo import DeliveryRangeRepository, StoreRepository
from backend.data.database import Database
from backend.data.profile_change_repo import ProfileChangeRepository
from backend.data.user_repo import UserRepository
from backend.services.audit_service import AuditService
from backend.services.notification_service import NotificationService
from shared.domain.enums import (
    ProfileChangeStatus,
    ProfileChangeTarget,
    UserRole,
)
from shared.domain.exceptions import (
    ConcurrentUpdateError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from shared.domain.ids import new_change_request_id
from shared.domain.models import ProfileChangeRequest, Store, User, now

_PHONE_PATTERN = re.compile(r"^1\d{10}$")

_STORE_FIELDS = (
    "name",
    "business_hours",
    "contact",
    "address",
    "region_code",
    "area_name",
    "longitude",
    "latitude",
    "description",
)


class ApprovalService:
    """店铺与骑手资料的提交、审批与查询。"""

    def __init__(
        self,
        db: Database,
        changes: ProfileChangeRepository,
        stores: StoreRepository,
        ranges: DeliveryRangeRepository,
        users: UserRepository,
        audit: AuditService,
        notifications: NotificationService,
    ) -> None:
        self.db = db
        self.changes = changes
        self.stores = stores
        self.ranges = ranges
        self.users = users
        self.audit = audit
        self.notifications = notifications

    # ---------- 商家提交店铺资料 ----------

    def submit_store_change(
        self,
        merchant: User,
        store_id: str,
        name: str,
        business_hours: str,
        contact: str,
        address: str,
        region_code: str,
        area_name: str,
        longitude: float,
        latitude: float,
        description: str,
    ) -> ProfileChangeRequest:
        """商家提交店铺档案变更，等待管理员审核。"""
        self._require_role(merchant, UserRole.MERCHANT)
        store = self._owned_store(merchant, store_id)
        payload = {
            "name": name.strip(),
            "business_hours": business_hours.strip(),
            "contact": contact.strip(),
            "address": address.strip(),
            "region_code": region_code.strip(),
            "area_name": area_name.strip(),
            "longitude": float(longitude),
            "latitude": float(latitude),
            "description": description.strip(),
        }
        self._validate_store_payload(payload)
        before = self._store_snapshot(store)
        if not _has_change(before, payload):
            raise ValidationError("资料没有变化，无需提交审核")
        return self._submit(
            ProfileChangeTarget.STORE, store.store_id, store.name, merchant, payload, before
        )

    def store_pending(self, merchant: User, store_id: str) -> ProfileChangeRequest | None:
        """返回该店铺当前待审核的变更，用于界面提示。"""
        self._require_role(merchant, UserRole.MERCHANT)
        self._owned_store(merchant, store_id)
        return self.changes.find_pending(ProfileChangeTarget.STORE, store_id)

    # ---------- 骑手提交个人资料 ----------

    def submit_courier_change(
        self, courier: User, name: str, phone: str
    ) -> ProfileChangeRequest:
        """骑手提交姓名或手机号变更，等待管理员审核。"""
        self._require_role(courier, UserRole.COURIER)
        current = self.users.get(courier.user_id)
        if current is None:
            raise NotFoundError("骑手账号不存在")
        payload = {"name": name.strip(), "phone": phone.strip()}
        if not payload["name"]:
            raise ValidationError("姓名不能为空")
        if not _PHONE_PATTERN.match(payload["phone"]):
            raise ValidationError("请输入 11 位手机号")
        before = {"name": current.name, "phone": current.phone}
        if not _has_change(before, payload):
            raise ValidationError("资料没有变化，无需提交审核")
        return self._submit(
            ProfileChangeTarget.COURIER,
            current.user_id,
            current.name,
            courier,
            payload,
            before,
        )

    def courier_pending(self, courier: User) -> ProfileChangeRequest | None:
        """返回该骑手当前待审核的变更。"""
        self._require_role(courier, UserRole.COURIER)
        return self.changes.find_pending(ProfileChangeTarget.COURIER, courier.user_id)

    def current_profile(self, user: User) -> User:
        """返回数据库中的最新账号资料，避免前端沿用登录时的旧值。"""
        current = self.users.get(user.user_id)
        if current is None:
            raise NotFoundError("账号不存在")
        return current

    # ---------- 管理员审核 ----------

    def list_requests(
        self, admin: User, status: str | ProfileChangeStatus | None = None
    ) -> list[ProfileChangeRequest]:
        """管理员查看资料变更申请，``status`` 为空时返回全部。"""
        self._require_role(admin, UserRole.ADMIN)
        parsed: ProfileChangeStatus | None = None
        if isinstance(status, ProfileChangeStatus):
            parsed = status
        elif status is not None:
            try:
                parsed = ProfileChangeStatus.from_value(str(status))
            except ValueError as exc:
                raise ValidationError("无效的审核状态") from exc
        return self.changes.list_by_status(parsed)

    def approve_request(
        self, admin: User, request_id: str, note: str = ""
    ) -> ProfileChangeRequest:
        """通过申请：把变更写入正式档案，并同步店铺配送范围。"""
        self._require_role(admin, UserRole.ADMIN)
        request = self._pending(request_id)
        with self.db.transaction():
            if not self.changes.mark_reviewed(
                request_id,
                ProfileChangeStatus.APPROVED,
                admin.user_id,
                admin.name,
                note.strip(),
            ):
                raise ConcurrentUpdateError("申请已被其他管理员处理")
            if request.target_type is ProfileChangeTarget.STORE:
                self._apply_store(request)
            else:
                self._apply_courier(request)
            self.audit.log(
                admin,
                request.target_name,
                f"通过{request.target_type.value}资料变更",
                "成功",
                note.strip(),
            )
            self.notifications.notify(
                request.requester_id,
                "资料变更已通过",
                f"{request.target_type.value}「{request.target_name}」的资料变更已通过审核。",
            )
        return self.changes.get(request_id) or request

    def reject_request(
        self, admin: User, request_id: str, note: str
    ) -> ProfileChangeRequest:
        """驳回申请，正式档案保持不变。"""
        self._require_role(admin, UserRole.ADMIN)
        if not note.strip():
            raise ValidationError("请填写驳回原因")
        request = self._pending(request_id)
        with self.db.transaction():
            if not self.changes.mark_reviewed(
                request_id,
                ProfileChangeStatus.REJECTED,
                admin.user_id,
                admin.name,
                note.strip(),
            ):
                raise ConcurrentUpdateError("申请已被其他管理员处理")
            self.audit.log(
                admin,
                request.target_name,
                f"驳回{request.target_type.value}资料变更",
                "成功",
                note.strip(),
            )
            self.notifications.notify(
                request.requester_id,
                "资料变更被驳回",
                f"{request.target_type.value}「{request.target_name}」的资料变更被驳回：{note.strip()}",
            )
        return self.changes.get(request_id) or request

    # ---------- 内部工具 ----------

    def _submit(
        self,
        target_type: ProfileChangeTarget,
        target_id: str,
        target_name: str,
        requester: User,
        payload: dict[str, object],
        before: dict[str, object],
    ) -> ProfileChangeRequest:
        with self.db.transaction():
            existing = self.changes.find_pending(target_type, target_id)
            if existing is not None:
                existing.target_name = target_name
                existing.requester_id = requester.user_id
                existing.requester_name = requester.name
                existing.payload = payload
                existing.before = before
                existing.created_at = now()
                self.changes.update_pending(existing)
                return existing
            request = ProfileChangeRequest(
                request_id=new_change_request_id(),
                target_type=target_type,
                target_id=target_id,
                target_name=target_name,
                requester_id=requester.user_id,
                requester_name=requester.name,
                payload=payload,
                status=ProfileChangeStatus.PENDING,
                before=before,
            )
            self.changes.add(request)
            return request

    def _apply_store(self, request: ProfileChangeRequest) -> None:
        store = self.stores.get(request.target_id)
        if store is None:
            raise NotFoundError("店铺不存在，无法应用变更")
        payload = {key: request.payload[key] for key in _STORE_FIELDS}
        self._validate_store_payload(payload)
        store.name = str(payload["name"])
        store.business_hours = str(payload["business_hours"])
        store.contact = str(payload["contact"])
        store.address = str(payload["address"])
        store.region_code = str(payload["region_code"])
        store.area_name = str(payload["area_name"])
        store.longitude = float(payload["longitude"])
        store.latitude = float(payload["latitude"])
        store.description = str(payload["description"])
        self.stores.update_profile(store)
        self.ranges.update_area(
            store.store_id, store.region_code, store.area_name
        )

    def _apply_courier(self, request: ProfileChangeRequest) -> None:
        user = self.users.get(request.target_id)
        if user is None:
            raise NotFoundError("骑手账号不存在，无法应用变更")
        name = str(request.payload.get("name", "")).strip()
        phone = str(request.payload.get("phone", "")).strip()
        if not name:
            raise ValidationError("姓名不能为空")
        if not _PHONE_PATTERN.match(phone):
            raise ValidationError("请输入 11 位手机号")
        self.users.update_profile(user.user_id, name, phone)

    def _pending(self, request_id: str) -> ProfileChangeRequest:
        request = self.changes.get(request_id)
        if request is None:
            raise NotFoundError("资料变更申请不存在")
        if request.status is not ProfileChangeStatus.PENDING:
            raise ValidationError("该申请已处理，不能重复操作")
        return request

    def _owned_store(self, merchant: User, store_id: str) -> Store:
        store = self.stores.get(store_id)
        if store is None:
            raise NotFoundError("店铺不存在")
        if store.merchant_id != merchant.user_id:
            raise PermissionDeniedError("无权修改其他商家的店铺")
        return store

    @staticmethod
    def _validate_store_payload(payload: dict[str, object]) -> None:
        if not str(payload.get("name", "")).strip():
            raise ValidationError("店铺名称不能为空")
        if not str(payload.get("address", "")).strip():
            raise ValidationError("店铺地址不能为空")
        if not str(payload.get("region_code", "")).strip():
            raise ValidationError("区域不能为空")
        if not str(payload.get("area_name", "")).strip():
            raise ValidationError("片区不能为空")

    @staticmethod
    def _store_snapshot(store: Store) -> dict[str, object]:
        return {
            "name": store.name,
            "business_hours": store.business_hours,
            "contact": store.contact,
            "address": store.address,
            "region_code": store.region_code,
            "area_name": store.area_name,
            "longitude": store.longitude,
            "latitude": store.latitude,
            "description": store.description,
        }

    @staticmethod
    def _require_role(user: User, role: UserRole) -> None:
        if user.role is not role:
            raise PermissionDeniedError("当前角色无权执行该操作")


def _has_change(before: dict[str, object], payload: dict[str, object]) -> bool:
    """字段级比较；经纬度按数值比较，其余按文本比较。"""
    for key, value in payload.items():
        old = before.get(key)
        if isinstance(value, (int, float)) and isinstance(old, (int, float)):
            if abs(float(value) - float(old)) > 1e-9:
                return True
            continue
        if str(old) != str(value):
            return True
    return False
