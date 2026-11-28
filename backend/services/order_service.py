"""订单用例服务。

订单是系统唯一的状态权威：支付与配送只通过本服务回写主状态，
所有迁移都经过 ``OrderStateMachine`` 白名单校验，并写入状态轨迹。
"""

from __future__ import annotations

from datetime import timedelta

from backend.data.catalog_repo import DishRepository, StoreRepository
from backend.data.cart_repo import CartRepository
from backend.data.database import Database
from backend.data.delivery_repo import DeliveryTaskRepository
from backend.data.order_repo import OrderRepository
from backend.data.user_repo import UserRepository
from backend.services.audit_service import AuditService
from backend.services.cart_service import CartService
from backend.services.notification_service import NotificationService
from backend.services.payment_service import PaymentService
from shared.domain.enums import (
    AllocationMethod,
    DeliveryStatus,
    OrderStatus,
    PaymentStatus,
    RefundStatus,
    UserRole,
)
from shared.domain.exceptions import (
    InsufficientStockError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from shared.domain.ids import new_order_no, new_task_id
from shared.domain.models import (
    DeliveryTask,
    Order,
    OrderDetail,
    OrderItem,
    OrderStatusChange,
    User,
    distance_km,
    now,
)
from shared.domain.order_state_machine import OrderAction, OrderStateMachine


class OrderService:
    """下单、接单、出餐、取消与查询。"""

    def __init__(
        self,
        db: Database,
        orders: OrderRepository,
        carts: CartRepository,
        dishes: DishRepository,
        stores: StoreRepository,
        users: UserRepository,
        tasks: DeliveryTaskRepository,
        cart_service: CartService,
        payments: PaymentService,
        audit: AuditService,
        notifications: NotificationService,
    ) -> None:
        self.db = db
        self.orders = orders
        self.carts = carts
        self.dishes = dishes
        self.stores = stores
        self.users = users
        self.tasks = tasks
        self.cart_service = cart_service
        self.payments = payments
        self.audit = audit
        self.notifications = notifications
        self.state_machine = OrderStateMachine()

    # ---------- 顾客下单 ----------

    def place_order(
        self,
        customer: User,
        cart_id: str,
        address_id: str,
        remark: str = "",
        channel: str = "微信支付",
        auto_pay: bool = True,
    ) -> Order:
        """校验、锁库存、写订单快照并生成支付记录。"""
        self._require(customer, UserRole.CUSTOMER)
        quote = self.cart_service.quote(customer.user_id, cart_id, address_id)
        if quote.errors:
            raise ValidationError("；".join(quote.errors))
        if quote.address is None:
            raise ValidationError("请选择收货地址")
        order_no = new_order_no()
        with self.db.transaction():
            # 再次扣减库存，利用条件更新防止超卖
            for line in quote.lines:
                if not self.dishes.decrement_stock(line.dish.dish_id, line.quantity):
                    raise InsufficientStockError(f"「{line.dish.name}」库存不足，请刷新后重试")
            order = Order(
                order_no=order_no,
                customer_id=customer.user_id,
                store_id=quote.store.store_id,
                created_at=now(),
                goods_amount=quote.goods_amount,
                delivery_fee=quote.delivery_fee,
                total_amount=quote.total_amount,
                status=OrderStatus.PENDING_ACCEPT,
                payment_status=PaymentStatus.UNPAID,
                address_snapshot=quote.address.full_text,
                contact_snapshot=quote.address.contact,
                phone_snapshot=quote.address.phone,
                region_code=quote.address.region_code,
                longitude=quote.address.longitude,
                latitude=quote.address.latitude,
                remark=remark.strip()[:200],
                store_name=quote.store.name,
                customer_name=customer.name,
            )
            items = [
                OrderItem(
                    order_no=order_no,
                    dish_id=line.dish.dish_id,
                    dish_name=line.dish.name,
                    category_name=line.dish.category_name,
                    unit_price=line.dish.price,
                    quantity=line.quantity,
                    amount=line.subtotal,
                    remark=remark.strip()[:100],
                )
                for line in quote.lines
            ]
            self.orders.add(order)
            self.orders.add_items(items)
            self.payments.create_payment(order, channel)
            self.orders.add_status_change(
                OrderStatusChange(
                    record_id=0,
                    order_no=order_no,
                    from_status=OrderStatus.PENDING_ACCEPT,
                    to_status=OrderStatus.PENDING_ACCEPT,
                    changed_at=now(),
                    operator_id=customer.user_id,
                    operator_name=customer.name,
                    reason="创建订单",
                )
            )
            self.carts.delete(cart_id)
            self.notifications.notify(
                quote.store.merchant_id,
                "新订单提醒",
                f"新订单 {order_no}，金额 {order.total_amount.format()}，请及时接单。",
            )
            self.notifications.notify(
                customer.user_id,
                "下单成功",
                f"订单 {order_no} 已提交，等待商家接单。",
            )
            self.audit.log(
                customer,
                order_no,
                "创建订单",
                "成功",
                f"{quote.store.name} {order.total_amount.format()}",
            )
            if auto_pay:
                self.payments.pay(order_no, channel, customer)
        result = self.orders.get(order_no)
        if result is None:
            raise NotFoundError("订单创建失败")
        return result

    def pay_order(self, customer: User, order_no: str, channel: str) -> None:
        """顾客补支付。"""
        order = self._owned_order(customer, order_no)
        if order.customer_id != customer.user_id:
            raise PermissionDeniedError("无权支付他人订单")
        self.payments.pay(order_no, channel, customer)

    # ---------- 商家处理 ----------

    def accept_order(self, merchant: User, order_no: str) -> None:
        """接单：待接单 → 制作中。"""
        self._require(merchant, UserRole.MERCHANT)
        order = self._merchant_order(merchant, order_no)
        with self.db.transaction():
            self._transition(order, OrderStatus.PREPARING, OrderAction.ACCEPT, merchant)
            self.notifications.notify(
                order.customer_id, "商家已接单", f"订单 {order_no} 已接单，正在制作。"
            )
            self.audit.log(merchant, order_no, "接单", "成功")

    def reject_order(self, merchant: User, order_no: str, reason: str) -> None:
        """拒单：待接单 → 已取消，回补库存并退款。"""
        self._require(merchant, UserRole.MERCHANT)
        if not reason.strip():
            raise ValidationError("拒单原因必填")
        order = self._merchant_order(merchant, order_no)
        with self.db.transaction():
            self._transition(
                order, OrderStatus.CANCELLED, OrderAction.REJECT, merchant, reason.strip()
            )
            self._release_stock(order_no)
            self.notifications.notify(
                order.customer_id, "订单已取消", f"商家拒单：{reason.strip()}，退款将原路退回。"
            )
            self.audit.log(merchant, order_no, "拒单", "成功", reason.strip())
            if order.payment_status is PaymentStatus.PAID:
                self.payments.refund(order_no, f"商家拒单：{reason.strip()}", merchant)

    def mark_ready(
        self,
        merchant: User,
        order_no: str,
        method: AllocationMethod,
        courier_id: str | None = None,
    ) -> DeliveryTask:
        """制作完成并创建配送任务；指派则直接进入待取餐。"""
        self._require(merchant, UserRole.MERCHANT)
        order = self._merchant_order(merchant, order_no)
        store = self.stores.get(order.store_id)
        if store is None:
            raise NotFoundError("店铺不存在")
        if method is not AllocationMethod.GRAB:
            if not courier_id:
                raise ValidationError("请选择配送人员")
            courier = self.users.get(courier_id)
            if courier is None or courier.role is not UserRole.COURIER:
                raise ValidationError("配送人员不存在")
        distance = distance_km(
            store.latitude, store.longitude, order.latitude, order.longitude
        )
        task_status = (
            DeliveryStatus.UNASSIGNED
            if method is AllocationMethod.GRAB
            else DeliveryStatus.PENDING_PICKUP
        )
        task = DeliveryTask(
            task_id=new_task_id(),
            order_no=order_no,
            store_id=order.store_id,
            allocation_method=method,
            status=task_status,
            created_at=now(),
            courier_id=courier_id if method is not AllocationMethod.GRAB else None,
            accepted_at=now() if method is not AllocationMethod.GRAB else None,
            distance_km=distance,
            area_code=order.region_code,
        )
        with self.db.transaction():
            self._transition(
                order, OrderStatus.PENDING_DELIVERY, OrderAction.READY, merchant
            )
            self.tasks.add(task)
            if method is not AllocationMethod.GRAB:
                self._transition(
                    order,
                    OrderStatus.PENDING_PICKUP,
                    OrderAction.ASSIGN,
                    merchant,
                    f"{method.value}给 {courier_id}",
                )
                self.notifications.notify(
                    courier_id or "",
                    "配送任务",
                    f"订单 {order_no} 已指派给你，请及时取餐。",
                )
            else:
                for courier in self.users.list_by_role(UserRole.COURIER):
                    self.notifications.notify(
                        courier.user_id,
                        "抢单提醒",
                        f"订单 {order_no} 已出餐，开放抢单。",
                    )
            self.notifications.notify(
                order.customer_id, "商家已出餐", f"订单 {order_no} 已出餐，等待配送。"
            )
            self.audit.log(
                merchant,
                order_no,
                "标记制作完成",
                "成功",
                f"分配方式：{method.value}",
            )
        return task

    # ---------- 配送回写 ----------

    def move_to_pending_pickup(
        self,
        order_no: str,
        action: OrderAction,
        operator: User,
        reason: str = "",
    ) -> None:
        """抢单或指派成功后回写：待配送 → 待取餐。"""
        order = self._get(order_no)
        with self.db.transaction():
            self._transition(order, OrderStatus.PENDING_PICKUP, action, operator, reason)
            self.notifications.notify(
                order.customer_id, "骑手已接单", f"订单 {order_no} 已有骑手接单。"
            )

    def start_delivery(self, order_no: str, operator: User) -> None:
        """取餐回写：待取餐 → 配送中。"""
        order = self._get(order_no)
        with self.db.transaction():
            self._transition(order, OrderStatus.DELIVERING, OrderAction.PICKUP, operator)
            self.notifications.notify(
                order.customer_id, "配送中", f"订单 {order_no} 已取餐，正在配送。"
            )

    def complete_order(self, order_no: str, operator: User) -> None:
        """送达回写：配送中 → 已完成，并累计销量。"""
        order = self._get(order_no)
        with self.db.transaction():
            self._transition(
                order, OrderStatus.COMPLETED, OrderAction.DELIVER, operator
            )
            for item in self.orders.list_items(order_no):
                self.dishes.increment_sales(item.dish_id, item.quantity)
            self.stores.increment_sales(order.store_id)
            self.notifications.notify(
                order.customer_id, "订单已完成", f"订单 {order_no} 已送达，感谢使用。"
            )
            self.audit.log(operator, order_no, "确认送达", "成功")

    def return_to_pending_delivery(
        self, order_no: str, operator: User, reason: str
    ) -> None:
        """配送失败但可重派：配送中 → 待配送。"""
        order = self._get(order_no)
        with self.db.transaction():
            self._transition(
                order,
                OrderStatus.PENDING_DELIVERY,
                OrderAction.FAIL_REDISPATCH,
                operator,
                reason,
            )
            self.notifications.notify(
                order.customer_id, "配送异常", f"订单 {order_no} 配送失败，正在重新安排。"
            )
            self.audit.log(operator, order_no, "配送失败-重新派单", "成功", reason)

    def cancel_after_delivery_failure(
        self, order_no: str, operator: User, reason: str
    ) -> None:
        """配送失败且无法处理：取消并退款。"""
        order = self._get(order_no)
        with self.db.transaction():
            self._transition(
                order,
                OrderStatus.CANCELLED,
                OrderAction.FAIL_CANCEL,
                operator,
                reason,
            )
            self.notifications.notify(
                order.customer_id, "订单已取消", f"配送失败：{reason}，将为您退款。"
            )
            self.audit.log(operator, order_no, "配送失败-取消退款", "成功", reason)
            if order.payment_status is PaymentStatus.PAID:
                self.payments.refund(order_no, f"配送失败：{reason}", operator)

    # ---------- 取消与超时 ----------

    def cancel_order(
        self,
        operator: User,
        order_no: str,
        reason: str = "",
        *,
        action: OrderAction = OrderAction.CANCEL,
        release_stock: bool = True,
    ) -> None:
        """按角色与当前状态取消订单，统一触发退款。"""
        order = self._get(order_no)
        self._check_cancel_permission(operator, order)
        reason = reason.strip() or "顾客取消"
        with self.db.transaction():
            self._transition(order, OrderStatus.CANCELLED, action, operator, reason)
            if release_stock:
                self._release_stock(order_no)
            self.notifications.notify(
                order.customer_id, "订单已取消", f"订单 {order_no} 已取消：{reason}"
            )
            self.audit.log(operator, order_no, "取消订单", "成功", reason)
            if order.payment_status is PaymentStatus.PAID:
                self.payments.refund(order_no, reason, operator)

    def timeout_unaccepted_orders(self, operator: User, minutes: int = 15) -> int:
        """系统任务：超时未接单自动取消。"""
        deadline = now() - timedelta(minutes=minutes)
        candidates = self.orders.search(status=OrderStatus.PENDING_ACCEPT, limit=1000)
        count = 0
        for order in candidates:
            if order.created_at < deadline:
                self.cancel_order(
                    operator,
                    order.order_no,
                    f"超时 {minutes} 分钟未接单，系统自动取消",
                    action=OrderAction.TIMEOUT,
                )
                count += 1
        return count

    # ---------- 查询 ----------

    def get_detail(self, order_no: str, viewer: User) -> OrderDetail:
        order = self._get(order_no)
        store = self.stores.get(order.store_id)
        task = self.tasks.get_by_order(order_no)
        self._check_view_permission(viewer, order, store, task)
        customer = self.users.get(order.customer_id)
        courier = self.users.get(task.courier_id) if task and task.courier_id else None
        return OrderDetail(
            order=order,
            items=self.orders.list_items(order_no),
            payment=self.payments.get_payment(order_no),
            delivery=task,
            refund=self.payments.get_refund(order_no),
            status_changes=self.orders.list_status_changes(order_no),
            store=store,
            customer=customer,
            courier=courier,
        )

    def list_customer_orders(
        self,
        customer: User,
        keyword: str = "",
        status: OrderStatus | None = None,
        date_from: str = "",
        date_to: str = "",
    ) -> list[Order]:
        self._require(customer, UserRole.CUSTOMER)
        return self.orders.list_by_customer(
            customer.user_id, keyword, status, date_from, date_to
        )

    def list_store_orders(
        self,
        merchant: User,
        store_id: str,
        status: OrderStatus | None = None,
        keyword: str = "",
    ) -> list[Order]:
        self._require(merchant, UserRole.MERCHANT)
        store = self.stores.get(store_id)
        if store is None:
            raise NotFoundError("店铺不存在")
        if store.merchant_id != merchant.user_id:
            raise PermissionDeniedError("无权查看其他店铺订单")
        return self.orders.list_by_store(store_id, status, keyword)

    def search_orders(
        self,
        viewer: User,
        keyword: str = "",
        status: OrderStatus | None = None,
        date_from: str = "",
        date_to: str = "",
    ) -> list[Order]:
        if viewer.role is UserRole.ADMIN:
            return self.orders.search(keyword, status, date_from, date_to)
        if viewer.role is UserRole.MERCHANT:
            store = self._merchant_store(viewer)
            return self.orders.search(
                keyword, status, date_from, date_to, store_id=store.store_id
            )
        if viewer.role is UserRole.CUSTOMER:
            return self.orders.list_by_customer(
                viewer.user_id, keyword, status, date_from, date_to
            )
        raise PermissionDeniedError("当前角色无权查询订单列表")

    def list_status_changes(self, viewer: User, order_no: str) -> list[OrderStatusChange]:
        order = self._get(order_no)
        store = self.stores.get(order.store_id)
        task = self.tasks.get_by_order(order_no)
        self._check_view_permission(viewer, order, store, task)
        return self.orders.list_status_changes(order_no)

    def counts_for_store(self, store_id: str) -> dict[OrderStatus, int]:
        return self.orders.count_by_status(store_id)

    # ---------- 内部辅助 ----------

    @staticmethod
    def _require(user: User, role: UserRole) -> None:
        if user.role is not role:
            raise PermissionDeniedError(f"需要「{role.value}」角色")

    def _get(self, order_no: str) -> Order:
        order = self.orders.get(order_no)
        if order is None:
            raise NotFoundError("订单不存在")
        return order

    def _owned_order(self, customer: User, order_no: str) -> Order:
        self._require(customer, UserRole.CUSTOMER)
        order = self._get(order_no)
        if order.customer_id != customer.user_id:
            raise PermissionDeniedError("无权操作他人订单")
        return order

    def _merchant_store(self, merchant: User):
        stores = self.stores.list_by_merchant(merchant.user_id)
        if not stores:
            raise NotFoundError("当前商家尚未创建店铺")
        return stores[0]

    def _merchant_order(self, merchant: User, order_no: str) -> Order:
        order = self._get(order_no)
        store = self.stores.get(order.store_id)
        if store is None or store.merchant_id != merchant.user_id:
            raise PermissionDeniedError("无权操作其他店铺的订单")
        return order

    def _check_cancel_permission(self, operator: User, order: Order) -> None:
        if operator.role is UserRole.CUSTOMER:
            if order.customer_id != operator.user_id:
                raise PermissionDeniedError("无权取消他人订单")
            if order.status is not OrderStatus.PENDING_ACCEPT:
                raise ValidationError("商家接单后请联系商家处理取消")
        elif operator.role is UserRole.MERCHANT:
            store = self.stores.get(order.store_id)
            if store is None or store.merchant_id != operator.user_id:
                raise PermissionDeniedError("无权取消其他店铺订单")
            if order.status not in (OrderStatus.PENDING_ACCEPT, OrderStatus.PREPARING):
                raise ValidationError("当前状态不允许商家取消")
        elif operator.role is UserRole.ADMIN:
            if order.status.is_terminal:
                raise ValidationError("订单已结束，无法取消")
        else:
            raise PermissionDeniedError("当前角色无权取消订单")

    def _check_view_permission(self, viewer: User, order: Order, store, task) -> None:
        if viewer.role is UserRole.ADMIN:
            return
        if viewer.role is UserRole.CUSTOMER:
            if order.customer_id != viewer.user_id:
                raise PermissionDeniedError("无权查看他人订单")
            return
        if viewer.role is UserRole.MERCHANT:
            if store is None or store.merchant_id != viewer.user_id:
                raise PermissionDeniedError("无权查看其他店铺订单")
            return
        if viewer.role is UserRole.COURIER:
            if task is not None and task.courier_id in (None, viewer.user_id):
                return
            raise PermissionDeniedError("无权查看该配送任务")

    def _transition(
        self,
        order: Order,
        target: OrderStatus,
        action: OrderAction,
        operator: User,
        reason: str = "",
    ) -> None:
        """校验并执行一次状态迁移，写入轨迹。"""
        self.state_machine.ensure(order.status, target, action)
        self.orders.update_status(
            order.order_no,
            target,
            cancel_reason=reason if target is OrderStatus.CANCELLED else None,
            completed_at=now() if target is OrderStatus.COMPLETED else None,
        )
        self.orders.add_status_change(
            OrderStatusChange(
                record_id=0,
                order_no=order.order_no,
                from_status=order.status,
                to_status=target,
                changed_at=now(),
                operator_id=operator.user_id,
                operator_name=operator.name,
                reason=reason,
            )
        )
        order.status = target
        if target is OrderStatus.CANCELLED:
            order.cancel_reason = reason
            order.refund_status = (
                RefundStatus.REFUNDED if order.payment_status is PaymentStatus.PAID else None
            )

    def _release_stock(self, order_no: str) -> None:
        for item in self.orders.list_items(order_no):
            self.dishes.restore_stock(item.dish_id, item.quantity)
