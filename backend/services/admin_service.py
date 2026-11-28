"""平台监管服务。"""

from __future__ import annotations

from backend.data.audit_repo import OperationLogRepository
from backend.data.catalog_repo import DishRepository, StoreRepository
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
        logs: OperationLogRepository,
        audit: AuditService,
        notifications: NotificationService,
    ) -> None:
        self.stores = stores
        self.dishes = dishes
        self.orders = orders
        self.users = users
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

    @staticmethod
    def _require_admin(admin: User) -> None:
        if admin.role is not UserRole.ADMIN:
            raise PermissionDeniedError("需要「平台管理员」角色")
