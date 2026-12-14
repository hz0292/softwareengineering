"""跨模块集成测试：通过真实 HTTP 服务串起多个子系统。

与 ``tests/base.py`` 的单元测试不同，这里不使用服务对象直调，而是像浏览器一样
通过 ``ApiServer`` 暴露的 HTTP 接口驱动完整业务链路，验证“模块之间的契约”
（参数编码、令牌注入、状态机推进、审计落库、统计口径）是否一致。

覆盖模块（≥5 个）：
    auth（登录/令牌）、account（地址）、catalog（店铺/菜品）、cart（购物车）、
    order（下单/取消/完成）、delivery（抢单/取餐/送达）、payment（支付/退款状态）、
    registration（注册申请）、approval（资料变更审核）、stats（统计）、
    admin（审计日志/监管）。

运行：
    cd 实验4_241220036_华胄/test
    python -m pytest tests/test_integration.py -v
"""

from __future__ import annotations

import json
import urllib.request
import unittest

from backend.server import ApiServer
from frontend.api_client import ApiClient
from shared.domain.enums import (
    AllocationMethod,
    BusinessStatus,
    DeliveryStatus,
    OrderStatus,
    PaymentStatus,
    ProfileChangeStatus,
    RefundStatus,
    ShelfStatus,
    SupervisionAction,
    UserRole,
)
from shared.domain.money import Money
from tests.base import ServiceTestCase


class IntegrationTestCase(ServiceTestCase):
    """每个用例都启动一个独立的真实 HTTP 服务（随机端口 + 临时数据库）。"""

    def setUp(self) -> None:
        super().setUp()
        self.server = ApiServer(self.container, port=0)
        self.server.start_background()
        self.client = ApiClient(self.server.base_url)

    def tearDown(self) -> None:
        self.client.close()
        self.server.shutdown()
        super().tearDown()

    def new_client(self) -> ApiClient:
        client = ApiClient(self.server.base_url)
        self.addCleanup(client.close)
        return client

    def login_client(self, client: ApiClient, account: str, role: UserRole, password: str = "123456"):
        return client.auth.login(account, password, role)

    def post_json(self, path: str, payload: dict) -> dict:
        request = urllib.request.Request(
            f"{self.server.base_url}{path}",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            self.assertEqual(response.status, 200)
            return json.loads(response.read().decode("utf-8"))


class OrderLifecycleIntegrationTest(IntegrationTestCase):
    """顾客下单 -> 商家接单 -> 骑手配送 -> 完成，跨 auth/account/catalog/cart/order/delivery。"""

    def test_place_deliver_and_query_stats(self) -> None:
        customer = self.login_client(self.client, "customer1", UserRole.CUSTOMER)

        # account + catalog：读取默认地址、检索菜品、查看店铺
        address = self.client.account.default_address(customer.user_id)
        self.assertEqual(address.address_id, "a1")
        dishes = self.client.catalog.search_dishes(keyword="牛肉")
        self.assertEqual([dish.dish_id for dish in dishes], ["d1"])
        stores = self.client.catalog.list_stores()
        self.assertTrue(all(store.status is BusinessStatus.OPEN for store in stores))

        # cart + order：加购、询价、下单并支付
        cart = self.client.cart.add_dish(customer.user_id, "d1", 2)
        quote = self.client.cart.quote(customer.user_id, cart.cart_id, address.address_id)
        self.assertEqual(quote.total_amount, Money.from_cents(4700))
        order = self.client.order.place_order(
            customer, cart.cart_id, address.address_id, "少辣", "微信支付", True
        )
        self.assertIs(order.payment_status, PaymentStatus.PAID)
        self.assertIs(order.status, OrderStatus.PENDING_ACCEPT)

        # order + delivery：商家接单出餐，骑手抢单、取餐、送达
        merchant = self.new_client()
        merchant_user = self.login_client(merchant, "merchant1", UserRole.MERCHANT)
        merchant.order.accept_order(merchant_user, order.order_no)
        task = merchant.order.mark_ready(merchant_user, order.order_no, AllocationMethod.GRAB)
        self.assertIs(task.status, DeliveryStatus.UNASSIGNED)

        courier = self.new_client()
        courier_user = self.login_client(courier, "courier1", UserRole.COURIER)
        board = courier.delivery.board(courier_user)
        self.assertIn(order.order_no, [item.order.order_no for item in board])
        courier.delivery.grab(courier_user, order.order_no)
        courier.delivery.pickup(courier_user, order.order_no)
        courier.delivery.deliver(courier_user, order.order_no)

        detail = self.client.order.get_detail(order.order_no, customer)
        self.assertIs(detail.order.status, OrderStatus.COMPLETED)
        self.assertIs(detail.delivery.status, DeliveryStatus.COMPLETED)

        # stats + admin：统计与审计日志能看到这次完整链路
        admin = self.new_client()
        admin_user = self.login_client(admin, "admin", UserRole.ADMIN)
        summary = admin.stats.summary(*admin.stats.default_range(1))
        self.assertGreaterEqual(summary.valid_order_count, 1)
        self.assertEqual(summary.sales_amount, Money.from_cents(4700))
        logs = admin.admin.list_logs(keyword="订单")
        self.assertTrue(logs)
        self.assertTrue(all(log.operator_id for log in logs))


class MerchantOnboardingIntegrationTest(IntegrationTestCase):
    """商家申请 -> 管理员审批 -> 上架菜品 -> 顾客可见，跨 registration/approval/catalog/auth。"""

    def test_apply_approve_and_publish_dish(self) -> None:
        applied = self.post_json(
            "/api/apply",
            {
                "account": "integration_shop",
                "password": "secret1",
                "name": "集成店主",
                "phone": "13800000123",
                "role": "商家",
            },
        )
        self.assertEqual(applied["status"], "pending")
        request_id = applied["request"]["request_id"]

        admin = self.new_client()
        admin_user = self.login_client(admin, "admin", UserRole.ADMIN)
        created = admin.registration.approve_request(admin_user, request_id)
        self.assertIs(created.role, UserRole.MERCHANT)

        merchant = self.new_client()
        merchant_user = self.login_client(
            merchant, "integration_shop", UserRole.MERCHANT, password="secret1"
        )
        self.assertEqual(merchant_user.role, UserRole.MERCHANT)

        # approval + catalog：已有商家提交资料变更，审核通过后才生效
        owner = self.new_client()
        owner_user = self.login_client(owner, "merchant1", UserRole.MERCHANT)
        change = owner.approval.submit_store_change(
            owner_user,
            "s1",
            "集成测试店",
            "10:00-22:00",
            "010-10000000",
            "朝阳区建国路 88 号",
            "朝阳区",
            "建国路片区",
            116.397,
            39.908,
            "集成测试",
        )
        self.assertIs(change.status, ProfileChangeStatus.PENDING)
        approved = admin.approval.approve_request(admin_user, change.request_id)
        self.assertIs(approved.status, ProfileChangeStatus.APPROVED)
        self.assertEqual(owner.catalog.get_store("s1").name, "集成测试店")

        # catalog：店主创建分类并上架菜品，顾客端立即可见
        category = owner.catalog.create_category(owner_user, "s1", "集成主食")
        dish = owner.catalog.save_dish(
            owner_user,
            "s1",
            category.category_id,
            "集成牛肉饭",
            Money.from_yuan("18.00"),
            "集成测试菜品",
            ShelfStatus.ON_SHELF,
        )
        self.assertTrue(dish.dish_id)
        customer = self.new_client()
        self.login_client(customer, "customer1", UserRole.CUSTOMER)
        found = customer.catalog.search_dishes(keyword="集成牛肉饭")
        self.assertEqual([item.dish_id for item in found], [dish.dish_id])


class RefundAuditIntegrationTest(IntegrationTestCase):
    """下单 -> 取消退款 -> 管理员监管 -> 统计与日志一致，跨 order/payment/admin/stats。"""

    def test_cancel_refund_and_supervision(self) -> None:
        customer = self.login_client(self.client, "customer1", UserRole.CUSTOMER)
        cart = self.client.cart.add_dish(customer.user_id, "d1", 1)
        order = self.client.order.place_order(
            customer, cart.cart_id, "a1", "", "支付宝", True
        )
        self.client.order.cancel_order(customer, order.order_no, "集成测试取消")

        detail = self.client.order.get_detail(order.order_no, customer)
        self.assertIs(detail.order.status, OrderStatus.CANCELLED)
        self.assertIs(detail.order.payment_status, PaymentStatus.REFUNDED)
        self.assertIs(detail.order.refund_status, RefundStatus.REFUNDED)

        admin = self.new_client()
        admin_user = self.login_client(admin, "admin", UserRole.ADMIN)
        store = admin.admin.supervise_store(
            admin_user, "s1", SupervisionAction.SUSPEND, "集成测试监管"
        )
        self.assertIs(store.status, BusinessStatus.SUSPENDED)
        summary = admin.stats.summary(*admin.stats.default_range(1))
        self.assertGreaterEqual(summary.refund_count, 1)

        logs = admin.admin.list_logs(keyword="退款")
        self.assertTrue(logs)


if __name__ == "__main__":
    unittest.main()
