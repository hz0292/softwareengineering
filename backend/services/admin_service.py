"""平台监管服务。"""

from __future__ import annotations

from backend.data.audit_repo import OperationLogRepository
from backend.data.catalog_repo import DishRepository, StoreRepository
from backend.data.delivery_repo import DeliveryTaskRepository
from backend.data.order_repo import OrderRepository
from backend.data.user_repo import UserRepository
from backend.services.audit_service import AuditService
from backend.services.notification_service import NotificationService
from shared.domain.enums import (
    BusinessStatus,
    DishSupervisionAction,
    ShelfStatus,
    SupervisionAction,
    UserRole,
)
from shared.domain.exceptions import NotFoundError, PermissionDeniedError, ValidationError
from shared.domain.models import Dish, OperationLog, Store, User


class AdminService:
    """店铺与菜品监管、日志追溯。"""

    def __init__(
        self,
        stores: StoreRepository,
        dishes: DishRepository,
        orders: OrderRepository,
        users: UserRepository,
        tasks: DeliveryTaskRepository,
        logs: OperationLogRepository,
        audit: AuditService,
        notifications: NotificationService,
    ) -> None:
        self.stores = stores
        self.dishes = dishes
        self.orders = orders
        self.users = users
        self.tasks = tasks
        self.logs = logs
        self.audit = audit
        self.notifications = notifications

    def list_stores(self, keyword: str = "") -> list[Store]:
        return self.stores.list_all(keyword)

    def list_dishes(
        self,
        keyword: str = "",
        store_id: str | None = None,
        shelf_status: ShelfStatus | None = None,
    ) -> list[Dish]:
        if store_id:
            return self.dishes.list_by_store(store_id, keyword, None, shelf_status)
        # 全量检索：默认包含下架菜品，便于监管
        return self.dishes.search(
            keyword=keyword,
            include_off_shelf=True,
            store_id=store_id,
            shelf_status=shelf_status,
        )

    def supervise_store(
        self,
        admin: User,
        store_id: str,
        action: SupervisionAction,
        reason: str,
    ) -> Store:
        """三级处置：暂停营业、关闭店铺、恢复营业。"""
        self._require_admin(admin)
        if not reason.strip():
            raise ValidationError("处置原因必填")
        store = self.stores.get(store_id)
        if store is None:
            raise NotFoundError("店铺不存在")
        if action is SupervisionAction.SUSPEND:
            target = BusinessStatus.SUSPENDED
        elif action is SupervisionAction.CLOSE:
            target = BusinessStatus.CLOSED
        elif action is SupervisionAction.RESUME:
            target = BusinessStatus.OPEN
        else:  # pragma: no cover - 枚举穷举保护
            raise ValidationError("未知处置动作")
        self.stores.update_status(store_id, target)
        if action in (SupervisionAction.SUSPEND, SupervisionAction.CLOSE):
            self.stores.increment_violation(store_id)
        if action is SupervisionAction.CLOSE:
            for dish in self.dishes.list_by_store(store_id):
                self.dishes.set_shelf_status(dish.dish_id, ShelfStatus.OFF_SHELF)
        self.audit.log(admin, store.name, action.value, "成功", reason.strip())
        self.notifications.notify(
            store.merchant_id,
            "平台处置通知",
            f"店铺「{store.name}」被{action.value}：{reason.strip()}",
        )
        return self.stores.get(store_id) or store

    def supervise_dish(
        self,
        admin: User,
        dish_id: str,
        action: DishSupervisionAction,
        reason: str,
    ) -> Dish:
        """下架或恢复上架菜品。"""
        self._require_admin(admin)
        if not reason.strip():
            raise ValidationError("处置原因必填")
        dish = self.dishes.get(dish_id)
        if dish is None:
            raise NotFoundError("菜品不存在")
        target = (
            ShelfStatus.OFF_SHELF
            if action is DishSupervisionAction.OFF_SHELF
            else ShelfStatus.ON_SHELF
        )
        self.dishes.set_shelf_status(dish_id, target)
        store = self.stores.get(dish.store_id)
        self.audit.log(admin, dish.name, action.value, "成功", reason.strip())
        if store is not None:
            self.notifications.notify(
                store.merchant_id,
                "菜品处置通知",
                f"菜品「{dish.name}」被{action.value}：{reason.strip()}",
            )
        return self.dishes.get(dish_id) or dish

    def list_logs(
        self,
        keyword: str = "",
        date_from: str = "",
        date_to: str = "",
        limit: int = 300,
    ) -> list[OperationLog]:
        return self.logs.list_logs(keyword, date_from, date_to, limit)

    # ---------- 账号管理 ----------

    def list_users(
        self,
        admin: User,
        keyword: str = "",
        role: str | UserRole | None = None,
    ) -> list[User]:
        """列出全部账号，可按关键词与角色筛选。"""
        self._require_admin(admin)
        parsed: UserRole | None = None
        if isinstance(role, UserRole):
            parsed = role
        elif role:
            try:
                parsed = UserRole.from_value(str(role))
            except ValueError as exc:
                raise ValidationError("无效的账号角色") from exc
        return self.users.list_users(keyword.strip(), parsed)

    def deactivate_user(self, admin: User, user_id: str, reason: str) -> User:
        """注销账号：禁止登录，历史订单与资料保留。"""
        self._require_admin(admin)
        if not reason.strip():
            raise ValidationError("请填写注销原因")
        target = self.users.get(user_id)
        if target is None:
            raise NotFoundError("账号不存在")
        if target.user_id == admin.user_id:
            raise ValidationError("不能注销自己的账号")
        if not target.is_active:
            raise ValidationError("该账号已经注销")
        if target.role is UserRole.ADMIN and self.users.count_active_admins() <= 1:
            raise ValidationError("至少保留一名可用的平台管理员")
        if (
            target.role is UserRole.COURIER
            and self.tasks.count_active_by_courier(target.user_id) > 0
        ):
            raise ValidationError("该骑手还有进行中的配送任务，完成后再注销")
        self.users.set_active(target.user_id, False)
        self.audit.log(admin, target.account, "注销账号", "成功", reason.strip())
        self.notifications.notify(
            target.user_id,
            "账号已注销",
            f"你的账号「{target.account}」已被平台注销：{reason.strip()}",
        )
        return self.users.get(target.user_id) or target

    def reactivate_user(self, admin: User, user_id: str) -> User:
        """恢复已注销的账号，使其可以重新登录。"""
        self._require_admin(admin)
        target = self.users.get(user_id)
        if target is None:
            raise NotFoundError("账号不存在")
        if target.is_active:
            raise ValidationError("该账号处于正常状态")
        self.users.set_active(target.user_id, True)
        self.audit.log(admin, target.account, "恢复账号", "成功", "")
        self.notifications.notify(
            target.user_id,
            "账号已恢复",
            f"你的账号「{target.account}」已恢复，可以重新登录。",
        )
        return self.users.get(target.user_id) or target

    @staticmethod
    def _require_admin(admin: User) -> None:
        if admin.role is not UserRole.ADMIN:
            raise PermissionDeniedError("需要「平台管理员」角色")
