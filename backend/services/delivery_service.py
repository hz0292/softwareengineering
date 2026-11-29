"""配送服务。

抢单通过仓储层的条件更新完成；取餐、送达、失败登记都会回写订单主状态。
"""

from __future__ import annotations

from backend.data.catalog_repo import StoreRepository
from backend.data.database import Database
from backend.data.delivery_repo import DeliveryTaskRepository
from backend.data.order_repo import OrderRepository
from backend.data.region_repo import RegionRepository
from backend.data.user_repo import UserRepository
from backend.services.audit_service import AuditService
from backend.services.notification_service import NotificationService
from backend.services.order_service import OrderService
from shared.domain.enums import (
    AllocationMethod,
    DeliveryStatus,
    OrderStatus,
    RefundAction,
    UserRole,
)
from shared.domain.exceptions import (
    ConcurrentUpdateError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from shared.domain.ids import new_task_id
from shared.domain.models import DeliveryBoardItem, DeliveryTask, User, now
from shared.domain.order_state_machine import OrderAction


class DeliveryService:
    """抢单、取餐、送达与配送失败处理。"""

    def __init__(
        self,
        db: Database,
        tasks: DeliveryTaskRepository,
        orders: OrderRepository,
        stores: StoreRepository,
        users: UserRepository,
        regions: RegionRepository,
        order_service: OrderService,
        audit: AuditService,
        notifications: NotificationService,
    ) -> None:
        self.db = db
        self.tasks = tasks
        self.orders = orders
        self.stores = stores
        self.users = users
        self.regions = regions
        self.order_service = order_service
        self.audit = audit
        self.notifications = notifications

    def board(
        self,
        courier: User,
        area_code: str | None = None,
        sort: str = "distance",
    ) -> list[DeliveryBoardItem]:
        """抢单大厅：只展示已出餐且尚未分配的任务。"""
        self._require_courier(courier)
        result: list[DeliveryBoardItem] = []
        for task in self.tasks.list_hall(area_code, sort):
            order = self.orders.get(task.order_no)
            store = self.stores.get(task.store_id)
            if order is None or store is None:
                continue
            result.append(
                DeliveryBoardItem(
                    task=task,
                    order=order,
                    store=store,
                    item_count=self.orders.count_items(order.order_no),
                    customer_name=order.contact_snapshot,
                    customer_phone=order.phone_snapshot,
                )
            )
        return result

    def my_tasks(
        self,
        courier: User,
        statuses: list[DeliveryStatus] | None = None,
    ) -> list[DeliveryBoardItem]:
        """配送人员自己的任务列表。"""
        self._require_courier(courier)
        result: list[DeliveryBoardItem] = []
        for task in self.tasks.list_by_courier(courier.user_id, statuses):
            order = self.orders.get(task.order_no)
            store = self.stores.get(task.store_id)
            if order is None or store is None:
                continue
            result.append(
                DeliveryBoardItem(
                    task=task,
                    order=order,
                    store=store,
                    item_count=self.orders.count_items(order.order_no),
                    customer_name=order.contact_snapshot,
                    customer_phone=order.phone_snapshot,
                )
            )
        return result

    def grab(self, courier: User, order_no: str) -> None:
        """抢单：条件更新保证一单一人，且骑手同一时间只能持有一单。"""
        self._require_courier(courier)
        if self.tasks.count_active_by_courier(courier.user_id) > 0:
            raise ValidationError("你还有进行中的配送任务，完成当前订单后才能抢新单")
        task = self.tasks.get_by_order(order_no)
        if task is None:
            raise NotFoundError("配送任务不存在")
        if task.status is not DeliveryStatus.UNASSIGNED or task.courier_id is not None:
            raise ConcurrentUpdateError("该订单已被其他配送人员抢走")
        order = self.orders.get(order_no)
        if order is None or order.status is not OrderStatus.PENDING_DELIVERY:
            raise ValidationError("订单当前不可抢单")
        with self.db.transaction():
            # 进入写事务后再次确认，防止同一骑手并发抢两单都通过事务外的检查
            if self.tasks.count_active_by_courier(courier.user_id) > 0:
                raise ValidationError(
                    "你还有进行中的配送任务，完成当前订单后才能抢新单"
                )
            if not self.tasks.grab(task.task_id, courier.user_id):
                raise ConcurrentUpdateError("该订单已被其他配送人员抢走")
            self.order_service.move_to_pending_pickup(
                order_no, OrderAction.GRAB, courier, "配送人员抢单"
            )
            self.notifications.notify(
                order.customer_id, "骑手已接单", f"订单 {order_no} 已由 {courier.name} 接单。"
            )
            self.audit.log(courier, order_no, "抢单", "成功")

    def accept_assignment(self, courier: User, order_no: str) -> None:
        """接受商家或平台的指派。"""
        self._require_courier(courier)
        task = self.tasks.get_by_order(order_no)
        if task is None or task.courier_id != courier.user_id:
            raise PermissionDeniedError("该任务未指派给你")
        if task.status is not DeliveryStatus.PENDING_ACCEPT:
            raise ValidationError("任务当前不需要确认接单")
        if self.tasks.count_active_by_courier(courier.user_id) > 1:
            raise ValidationError("你还有进行中的配送任务，完成当前订单后才能接新单")
        with self.db.transaction():
            self.tasks.accept(task.task_id, courier.user_id)
            self.order_service.move_to_pending_pickup(
                order_no, OrderAction.ASSIGN, courier, "配送人员确认指派"
            )
            self.audit.log(courier, order_no, "确认指派", "成功")

    def pickup(self, courier: User, order_no: str) -> None:
        """确认取餐：待取餐 → 配送中。"""
        self._require_courier(courier)
        task = self._owned_task(courier, order_no)
        if task.status is not DeliveryStatus.PENDING_PICKUP:
            raise ValidationError("任务当前不在待取餐状态")
        with self.db.transaction():
            if not self.tasks.pickup(task.task_id, courier.user_id):
                raise ConcurrentUpdateError("取餐状态更新失败，请刷新")
            self.order_service.start_delivery(order_no, courier)
            self.notifications.notify(
                self._customer_id(order_no), "配送中", f"订单 {order_no} 已取餐。"
            )
            self.audit.log(courier, order_no, "取餐", "成功")

    def deliver(self, courier: User, order_no: str) -> None:
        """确认送达：配送中 → 已完成。"""
        self._require_courier(courier)
        task = self._owned_task(courier, order_no)
        if task.status is not DeliveryStatus.DELIVERING:
            raise ValidationError("任务当前不在配送中状态")
        with self.db.transaction():
            if not self.tasks.deliver(task.task_id, courier.user_id):
                raise ConcurrentUpdateError("送达状态更新失败，请刷新")
            self.order_service.complete_order(order_no, courier)

    def fail(
        self,
        courier: User,
        order_no: str,
        reason: str,
        action: RefundAction,
    ) -> None:
        """登记配送失败，并选择重派或取消退款。"""
        self._require_courier(courier)
        if not reason.strip():
            raise ValidationError("请填写配送失败原因")
        task = self._owned_task(courier, order_no)
        if task.status is not DeliveryStatus.DELIVERING:
            raise ValidationError("任务当前不在配送中状态")
        order = self.orders.get(order_no)
        if order is None:
            raise NotFoundError("订单不存在")
        with self.db.transaction():
            if not self.tasks.mark_failed(task.task_id, courier.user_id, reason.strip()):
                raise ConcurrentUpdateError("配送状态更新失败，请刷新")
            if action is RefundAction.REDISPATCH:
                self.order_service.return_to_pending_delivery(
                    order_no, courier, reason.strip()
                )
                new_task = DeliveryTask(
                    task_id=new_task_id(),
                    order_no=order_no,
                    store_id=task.store_id,
                    allocation_method=AllocationMethod.GRAB,
                    status=DeliveryStatus.UNASSIGNED,
                    created_at=now(),
                    distance_km=task.distance_km,
                    area_code=task.area_code,
                )
                self.tasks.add(new_task)
                for other in self.users.list_by_role(UserRole.COURIER):
                    self.notifications.notify(
                        other.user_id,
                        "抢单提醒",
                        f"订单 {order_no} 配送失败后重新开放抢单。",
                    )
            else:
                self.order_service.cancel_after_delivery_failure(
                    order_no, courier, reason.strip()
                )
            self.audit.log(
                courier,
                order_no,
                f"配送失败-{action.value}",
                "成功",
                reason.strip(),
            )

    def list_areas(self) -> list[str]:
        """返回全部可选区域：已登记区域与开放任务所在区域的并集。"""
        areas = {
            item.area_code
            for item in self.tasks.list_hall()
            if item.area_code
        }
        areas.update(self.regions.list_all())
        return sorted(areas)

    def open_count(self) -> int:
        return self.tasks.count_open()

    def _owned_task(self, courier: User, order_no: str) -> DeliveryTask:
        task = self.tasks.get_by_order(order_no)
        if task is None:
            raise NotFoundError("配送任务不存在")
        if task.courier_id != courier.user_id:
            raise PermissionDeniedError("只能操作指派给自己的任务")
        return task

    def _customer_id(self, order_no: str) -> str:
        order = self.orders.get(order_no)
        if order is None:
            raise NotFoundError("订单不存在")
        return order.customer_id

    @staticmethod
    def _require_courier(courier: User) -> None:
        if courier.role is not UserRole.COURIER:
            raise PermissionDeniedError("需要「配送人员」角色")
