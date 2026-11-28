"""购物车、结算与订单主流程测试。"""

from __future__ import annotations

import unittest
from datetime import timedelta

from backend.data.mappers import datetime_text
from shared.domain.enums import (
    AllocationMethod,
    BusinessStatus,
    DeliveryStatus,
    OrderStatus,
    PaymentStatus,
    RefundStatus,
)
from shared.domain.exceptions import (
    InsufficientStockError,
    NotFoundError,
    PermissionDeniedError,
    StoreUnavailableError,
    ValidationError,
)
from shared.domain.models import now
from tests.base import ServiceTestCase


class CartServiceTest(ServiceTestCase):
    def test_add_dish_creates_cart(self) -> None:
        cart = self.add_to_cart("d1", 2)
        self.assertEqual(cart.customer_id, "u_cust")
        self.assertEqual(cart.store_id, "s1")
        lines = self.container.cart.lines(cart.cart_id)
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0].quantity, 2)
        self.assertEqual(lines[0].subtotal.cents, 4400)

    def test_add_sold_out_and_off_shelf(self) -> None:
        with self.assertRaises(ValidationError):
            self.add_to_cart("d2")
        with self.assertRaises(ValidationError):
            self.add_to_cart("d3")

    def test_add_when_store_suspended(self) -> None:
        self.container.catalog.set_business_status(
            self.merchant, "s1", BusinessStatus.SUSPENDED
        )
        with self.assertRaises(StoreUnavailableError):
            self.add_to_cart("d1")

    def test_stock_limit(self) -> None:
        self.add_to_cart("d1", 10)
        with self.assertRaises(InsufficientStockError):
            self.add_to_cart("d1", 1)

    def test_set_quantity_remove_clear(self) -> None:
        cart = self.add_to_cart("d1", 1)
        self.container.cart.set_quantity(self.customer.user_id, cart.cart_id, "d1", 3)
        self.assertEqual(self.container.cart.lines(cart.cart_id)[0].quantity, 3)
        with self.assertRaises(InsufficientStockError):
            self.container.cart.set_quantity(
                self.customer.user_id, cart.cart_id, "d1", 11
            )
        with self.assertRaises(ValidationError):
            self.container.cart.set_quantity(
                self.customer.user_id, cart.cart_id, "d1", -1
            )
        self.container.cart.remove_item(self.customer.user_id, cart.cart_id, "d1")
        self.assertEqual(self.container.cart.lines(cart.cart_id), [])
        self.add_to_cart("d1", 1)
        self.container.cart.clear(self.customer.user_id, cart.cart_id)
        self.assertEqual(self.container.cart.lines(cart.cart_id), [])

    def test_cart_ownership(self) -> None:
        cart = self.add_to_cart("d1", 1)
        with self.assertRaises(NotFoundError):
            self.container.cart.clear(self.customer2.user_id, cart.cart_id)
        with self.assertRaises(NotFoundError):
            self.container.cart.quote(self.customer2.user_id, cart.cart_id, "a3")

    def test_quote_valid(self) -> None:
        cart = self.add_to_cart("d1", 2)
        quote = self.container.cart.quote(self.customer.user_id, cart.cart_id, "a1")
        self.assertTrue(quote.can_submit)
        self.assertTrue(quote.address_ok)
        self.assertTrue(quote.range_ok)
        self.assertEqual(quote.goods_amount.cents, 4400)
        self.assertEqual(quote.delivery_fee.cents, 300)
        self.assertEqual(quote.total_amount.cents, 4700)
        self.assertEqual(quote.address_text, "通过")
        self.assertEqual(quote.range_text, "在范围内")

    def test_quote_out_of_range(self) -> None:
        cart = self.add_to_cart("d1", 1)
        quote = self.container.cart.quote(self.customer.user_id, cart.cart_id, "a2")
        self.assertFalse(quote.can_submit)
        self.assertFalse(quote.range_ok)
        self.assertIn("收货地址超出配送范围", quote.errors)

    def test_quote_missing_address(self) -> None:
        cart = self.add_to_cart("d1", 1)
        quote = self.container.cart.quote(self.customer.user_id, cart.cart_id, "missing")
        self.assertFalse(quote.can_submit)
        self.assertFalse(quote.address_ok)
        self.assertIn("请选择收货地址", quote.errors)

    def test_quote_empty_cart(self) -> None:
        cart = self.container.carts.get_or_create("u_cust", "s1")
        quote = self.container.cart.quote(self.customer.user_id, cart.cart_id, "a1")
        self.assertIn("购物车为空", quote.errors)
        self.assertEqual(quote.total_amount.cents, 0)

    def test_quote_store_suspended(self) -> None:
        cart = self.add_to_cart("d1", 1)
        self.container.stores.update_status("s1", BusinessStatus.SUSPENDED)
        quote = self.container.cart.quote(self.customer.user_id, cart.cart_id, "a1")
        self.assertFalse(quote.can_submit)
        self.assertTrue(any("暂停营业" in item for item in quote.errors))


class PlaceOrderTest(ServiceTestCase):
    def test_place_order_success(self) -> None:
        order = self.place_default_order(quantity=2)
        self.assertTrue(order.order_no.startswith("SO"))
        self.assertEqual(order.status, OrderStatus.PENDING_ACCEPT)
        self.assertEqual(order.payment_status, PaymentStatus.PAID)
        self.assertEqual(order.total_amount.cents, 4700)
        self.assertEqual(self.container.catalog.get_dish("d1").stock, 8)
        self.assertEqual(self.container.orders.count_items(order.order_no), 2)
        items = self.container.orders.list_items(order.order_no)
        self.assertEqual(items[0].dish_name, "香辣牛肉面")
        self.assertEqual(items[0].unit_price.cents, 2200)
        changes = self.container.orders.list_status_changes(order.order_no)
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0].from_status, OrderStatus.PENDING_ACCEPT)
        self.assertEqual(self.container.cart.list_carts(self.customer.user_id), [])

    def test_place_order_unpaid_then_pay(self) -> None:
        order = self.place_default_order(auto_pay=False)
        self.assertEqual(order.payment_status, PaymentStatus.UNPAID)
        self.container.order.pay_order(self.customer, order.order_no, "支付宝")
        updated = self.container.orders.get(order.order_no)
        self.assertEqual(updated.payment_status, PaymentStatus.PAID)
        payment = self.container.payments.get_by_order(order.order_no)
        self.assertEqual(payment.channel, "支付宝")
        self.assertIsNotNone(payment.paid_at)

    def test_place_order_out_of_range_keeps_stock(self) -> None:
        cart = self.add_to_cart("d1", 1)
        with self.assertRaises(ValidationError):
            self.container.order.place_order(
                self.customer, cart.cart_id, "a2", "", "微信支付", True
            )
        self.assertEqual(self.container.catalog.get_dish("d1").stock, 10)

    def test_place_order_suspended_store(self) -> None:
        cart = self.add_to_cart("d1", 1)
        self.container.stores.update_status("s1", BusinessStatus.SUSPENDED)
        with self.assertRaises(ValidationError):
            self.container.order.place_order(
                self.customer, cart.cart_id, "a1", "", "微信支付", True
            )

    def test_place_order_requires_customer_role(self) -> None:
        cart = self.add_to_cart("d1", 1)
        with self.assertRaises(PermissionDeniedError):
            self.container.order.place_order(
                self.merchant, cart.cart_id, "a1", "", "微信支付", True
            )

    def test_pay_other_customer_order(self) -> None:
        order = self.place_default_order(auto_pay=False)
        with self.assertRaises(PermissionDeniedError):
            self.container.order.pay_order(self.customer2, order.order_no, "微信支付")

    def test_order_detail(self) -> None:
        order = self.place_default_order()
        detail = self.container.order.get_detail(order.order_no, self.customer)
        self.assertEqual(detail.order.order_no, order.order_no)
        self.assertEqual(len(detail.items), 1)
        self.assertIsNotNone(detail.payment)
        self.assertIsNone(detail.delivery)
        self.assertEqual(detail.store.store_id, "s1")
        self.assertEqual(detail.customer.user_id, "u_cust")
        self.assertGreaterEqual(len(detail.status_changes), 1)

    def test_order_detail_permission(self) -> None:
        order = self.place_default_order()
        with self.assertRaises(PermissionDeniedError):
            self.container.order.get_detail(order.order_no, self.customer2)
        with self.assertRaises(PermissionDeniedError):
            self.container.order.get_detail(order.order_no, self.merchant2)
        detail = self.container.order.get_detail(order.order_no, self.admin)
        self.assertIsNotNone(detail)


class CancelAndRejectTest(ServiceTestCase):
    def test_customer_cancel_refunds_and_restores_stock(self) -> None:
        order = self.place_default_order(quantity=2)
        self.container.order.cancel_order(self.customer, order.order_no, "不想要了")
        updated = self.container.orders.get(order.order_no)
        self.assertEqual(updated.status, OrderStatus.CANCELLED)
        self.assertEqual(updated.payment_status, PaymentStatus.REFUNDED)
        self.assertEqual(updated.refund_status, RefundStatus.REFUNDED)
        self.assertEqual(self.container.catalog.get_dish("d1").stock, 10)
        refund = self.container.payment.get_refund(order.order_no)
        self.assertIsNotNone(refund)
        self.assertEqual(refund.status, RefundStatus.REFUNDED)

    def test_customer_cannot_cancel_after_accept(self) -> None:
        order = self.place_default_order()
        self.container.order.accept_order(self.merchant, order.order_no)
        with self.assertRaises(ValidationError):
            self.container.order.cancel_order(self.customer, order.order_no, "晚了")

    def test_cancel_other_customer_order(self) -> None:
        order = self.place_default_order()
        with self.assertRaises(PermissionDeniedError):
            self.container.order.cancel_order(self.customer2, order.order_no, "x")

    def test_merchant_reject(self) -> None:
        order = self.place_default_order()
        self.container.order.reject_order(self.merchant, order.order_no, "菜品售罄")
        updated = self.container.orders.get(order.order_no)
        self.assertEqual(updated.status, OrderStatus.CANCELLED)
        self.assertEqual(updated.cancel_reason, "菜品售罄")
        self.assertEqual(updated.payment_status, PaymentStatus.REFUNDED)
        self.assertEqual(self.container.catalog.get_dish("d1").stock, 10)

    def test_reject_requires_reason(self) -> None:
        order = self.place_default_order()
        with self.assertRaises(ValidationError):
            self.container.order.reject_order(self.merchant, order.order_no, "")

    def test_merchant2_cannot_accept(self) -> None:
        order = self.place_default_order()
        with self.assertRaises(PermissionDeniedError):
            self.container.order.accept_order(self.merchant2, order.order_no)

    def test_timeout_orders(self) -> None:
        order = self.place_default_order()
        old = datetime_text(now() - timedelta(minutes=30))
        self.container.db.execute(
            "UPDATE orders SET created_at = ? WHERE order_no = ?",
            (old, order.order_no),
        )
        count = self.container.order.timeout_unaccepted_orders(self.admin, 15)
        self.assertEqual(count, 1)
        self.assertEqual(self.order_status(order.order_no), OrderStatus.CANCELLED)


class MerchantFlowTest(ServiceTestCase):
    def test_accept_and_mark_ready_grab(self) -> None:
        order = self.place_default_order()
        self.container.order.accept_order(self.merchant, order.order_no)
        self.assertEqual(self.order_status(order.order_no), OrderStatus.PREPARING)
        task = self.container.order.mark_ready(
            self.merchant, order.order_no, AllocationMethod.GRAB
        )
        self.assertEqual(task.status, DeliveryStatus.UNASSIGNED)
        self.assertEqual(self.order_status(order.order_no), OrderStatus.PENDING_DELIVERY)
        self.assertGreaterEqual(task.distance_km, 0)

    def test_mark_ready_assign(self) -> None:
        order = self.place_default_order()
        self.container.order.accept_order(self.merchant, order.order_no)
        task = self.container.order.mark_ready(
            self.merchant,
            order.order_no,
            AllocationMethod.MERCHANT_ASSIGN,
            self.courier.user_id,
        )
        self.assertEqual(task.status, DeliveryStatus.PENDING_PICKUP)
        self.assertEqual(task.courier_id, self.courier.user_id)
        self.assertEqual(self.order_status(order.order_no), OrderStatus.PENDING_PICKUP)

    def test_assign_requires_courier(self) -> None:
        order = self.place_default_order()
        self.container.order.accept_order(self.merchant, order.order_no)
        with self.assertRaises(ValidationError):
            self.container.order.mark_ready(
                self.merchant, order.order_no, AllocationMethod.PLATFORM_DISPATCH
            )

    def test_mark_ready_wrong_state(self) -> None:
        order = self.place_default_order()
        with self.assertRaises(Exception):
            self.container.order.mark_ready(
                self.merchant, order.order_no, AllocationMethod.GRAB
            )

    def test_counts_and_lists(self) -> None:
        self.place_default_order()
        counts = self.container.order.counts_for_store("s1")
        self.assertEqual(counts[OrderStatus.PENDING_ACCEPT], 1)
        orders = self.container.order.list_store_orders(self.merchant, "s1")
        self.assertEqual(len(orders), 1)
        with self.assertRaises(PermissionDeniedError):
            self.container.order.list_store_orders(self.merchant2, "s1")
        with self.assertRaises(NotFoundError):
            self.container.order.list_store_orders(self.merchant, "missing")

    def test_search_orders_scope(self) -> None:
        order = self.place_default_order()
        admin_orders = self.container.order.search_orders(self.admin)
        self.assertEqual(len(admin_orders), 1)
        merchant_orders = self.container.order.search_orders(self.merchant)
        self.assertEqual(merchant_orders[0].order_no, order.order_no)
        customer_orders = self.container.order.search_orders(self.customer)
        self.assertEqual(len(customer_orders), 1)
        other_customer = self.container.order.search_orders(self.customer2)
        self.assertEqual(other_customer, [])
        with self.assertRaises(PermissionDeniedError):
            self.container.order.search_orders(self.courier)


if __name__ == "__main__":
    unittest.main()
