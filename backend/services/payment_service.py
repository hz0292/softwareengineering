"""支付与退款服务。

支付渠道为模拟实现：记录流水号并推进状态，不访问外部支付网关。
退款先写「退款中」，再在同一事务内完成，保证订单、支付、退款三张表一致。
"""

from __future__ import annotations

from backend.data.catalog_repo import StoreRepository
from backend.data.database import Database
from backend.data.order_repo import OrderRepository, PaymentRepository, RefundRepository
from backend.services.audit_service import AuditService
from backend.services.notification_service import NotificationService
from shared.domain.enums import PaymentStatus, RefundStatus
from shared.domain.exceptions import NotFoundError, PaymentError
from shared.domain.ids import new_payment_id, new_refund_id, transaction_no
from shared.domain.models import Order, PaymentRecord, RefundRecord, User, now


class PaymentService:
    """支付、退款与支付记录查询。"""

    def __init__(
        self,
        db: Database,
        orders: OrderRepository,
        payments: PaymentRepository,
        refunds: RefundRepository,
        stores: StoreRepository,
        audit: AuditService,
        notifications: NotificationService,
    ) -> None:
        self.db = db
        self.orders = orders
        self.payments = payments
        self.refunds = refunds
        self.stores = stores
        self.audit = audit
        self.notifications = notifications

    def create_payment(self, order: Order, channel: str) -> PaymentRecord:
        """为订单创建待支付记录。"""
        payment = PaymentRecord(
            payment_id=new_payment_id(),
            order_no=order.order_no,
            channel=channel,
            amount=order.total_amount,
            status=PaymentStatus.UNPAID,
        )
        self.payments.add(payment)
        return payment

    def pay(self, order_no: str, channel: str, operator: User) -> PaymentRecord:
        """完成支付，幂等。"""
        order = self.orders.get(order_no)
        if order is None:
            raise NotFoundError("订单不存在")
        payment = self.payments.get_by_order(order_no)
        if payment is None:
            raise PaymentError("订单缺少支付记录")
        if payment.status is PaymentStatus.PAID:
            return payment
        if payment.status is PaymentStatus.REFUNDED:
            raise PaymentError("订单已退款，不能再次支付")
        with self.db.transaction():
            self.payments.update_status(
                order_no,
                PaymentStatus.PAID,
                paid_at=now(),
                transaction_no=transaction_no(),
                channel=channel,
            )
            self.orders.update_payment_status(order_no, PaymentStatus.PAID)
            self.notifications.notify(order.customer_id, "支付成功", f"订单 {order_no} 支付成功。")
            store = self.stores.get(order.store_id)
            if store is not None:
                self.notifications.notify(
                    store.merchant_id, "支付成功", f"订单 {order_no} 已支付。"
                )
            self.audit.log(operator, order_no, "支付", "成功", f"{channel} {order.total_amount.format()}")
        updated = self.payments.get_by_order(order_no)
        if updated is None:
            raise PaymentError("支付记录更新失败")
        return updated

    def refund(
        self,
        order_no: str,
        reason: str,
        operator: User,
    ) -> RefundRecord:
        """发起退款，幂等；返回最新退款记录。"""
        order = self.orders.get(order_no)
        if order is None:
            raise NotFoundError("订单不存在")
        payment = self.payments.get_by_order(order_no)
        if payment is None:
            raise PaymentError("订单缺少支付记录")
        existing = self.refunds.get_by_order(order_no)
        if payment.status is PaymentStatus.REFUNDED:
            if existing is None:
                raise PaymentError("支付已退款但缺少退款记录")
            return existing
        if payment.status is not PaymentStatus.PAID:
            raise PaymentError("订单尚未支付，无法退款")
        if not reason.strip():
            raise PaymentError("退款原因不能为空")
        with self.db.transaction():
            refund = RefundRecord(
                refund_id=new_refund_id(),
                order_no=order_no,
                payment_id=payment.payment_id,
                amount=payment.amount,
                reason=reason.strip(),
                status=RefundStatus.PROCESSING,
                channel=payment.channel,
                created_at=now(),
            )
            self.refunds.add(refund)
            # 模拟渠道同步退款成功
            self.refunds.update_status(
                order_no, RefundStatus.REFUNDED, refunded_at=now()
            )
            self.payments.update_status(order_no, PaymentStatus.REFUNDED)
            self.orders.update_payment_status(order_no, PaymentStatus.REFUNDED)
            self.orders.update_refund_status(order_no, RefundStatus.REFUNDED)
            self.notifications.notify(
                order.customer_id,
                "退款成功",
                f"订单 {order_no} 退款 {payment.amount.format()} 已原路退回。",
            )
            self.audit.log(operator, order_no, "退款", "成功", reason.strip())
        result = self.refunds.get_by_order(order_no)
        if result is None:
            raise PaymentError("退款记录写入失败")
        return result

    def get_payment(self, order_no: str) -> PaymentRecord | None:
        return self.payments.get_by_order(order_no)

    def get_refund(self, order_no: str) -> RefundRecord | None:
        return self.refunds.get_by_order(order_no)
