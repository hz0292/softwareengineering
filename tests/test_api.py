"""HTTP 前后端接口测试。"""

from __future__ import annotations

import json
import unittest
import urllib.request

from backend.server import ApiServer
from frontend.api_client import ApiClient
from shared.domain.enums import (
    AllocationMethod,
    DeliveryStatus,
    OrderStatus,
    PaymentStatus,
    ProfileChangeStatus,
    RefundStatus,
    SupervisionAction,
    UserRole,
)
from shared.domain.exceptions import (
    AuthenticationError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from shared.domain.money import Money
from tests.base import ServiceTestCase


class ApiTestCase(ServiceTestCase):
    """在测试数据库上启动真实 HTTP 服务。"""

    def setUp(self) -> None:
        super().setUp()
        self.server = ApiServer(self.container, port=0)
        self.server.start_background()
        self.client = ApiClient(self.server.base_url)

    def tearDown(self) -> None:
        self.client.close()
        self.server.shutdown()
        super().tearDown()

    def login_api(self, account: str, role: UserRole) -> ApiClient:
        self.client.auth.login(account, "123456", role)
        return self.client


class ApiSessionTest(ApiTestCase):
    def test_health_and_login(self) -> None:
        self.assertTrue(self.client.health())
        user = self.client.auth.login("customer1", "123456", UserRole.CUSTOMER)
        self.assertEqual(user.user_id, "u_cust")
        self.assertEqual(user.role, UserRole.CUSTOMER)

    def test_static_web_assets(self) -> None:
        for path, expected in (
            ("/", "外卖点餐与配送系统"),
            ("/styles.css", "--primary"),
            ("/app.js", "boot();"),
        ):
            with urllib.request.urlopen(f"{self.server.base_url}{path}", timeout=5) as response:
                self.assertEqual(response.status, 200)
                body = response.read().decode("utf-8")
                self.assertIn(expected, body)

    def test_wrong_password_and_role(self) -> None:
        with self.assertRaises(ValidationError):
            self.client.auth.login("customer1", "wrong", UserRole.CUSTOMER)
        with self.assertRaises(PermissionDeniedError):
            self.client.auth.login("customer1", "123456", UserRole.MERCHANT)

    def test_requires_token(self) -> None:
        anonymous = ApiClient(self.server.base_url)
        try:
            with self.assertRaises(AuthenticationError):
                anonymous.catalog.search_dishes()
        finally:
            anonymous.close()

    def test_logout_invalidates_token(self) -> None:
        self.client.auth.login("customer1", "123456", UserRole.CUSTOMER)
        self.client.logout()
        with self.assertRaises(AuthenticationError):
            self.client.catalog.search_dishes()

    def test_authorization_header_is_case_insensitive(self) -> None:
        self.client.auth.login("customer1", "123456", UserRole.CUSTOMER)
        payload = {
            "service": "catalog",
            "method": "list_stores",
            "args": [],
            "kwargs": {},
        }
        request = urllib.request.Request(
            f"{self.server.base_url}/api/rpc",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "authorization": f"Bearer {self.client.token}",
            },
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            self.assertEqual(response.status, 200)


class ApiBusinessFlowTest(ApiTestCase):
    def _place_order(self) -> str:
        self.login_api("customer1", UserRole.CUSTOMER)
        cart = self.client.cart.add_dish("u_cust", "d1", 2)
        quote = self.client.cart.quote("u_cust", cart.cart_id, "a1")
        self.assertTrue(quote.can_submit)
        self.assertEqual(quote.total_amount, Money.from_cents(4700))
        order = self.client.order.place_order(
            self.client.user, cart.cart_id, "a1", "测试", "微信支付", True
        )
        return order.order_no

    def test_place_order_and_detail_types(self) -> None:
        order_no = self._place_order()
        detail = self.client.order.get_detail(order_no, self.client.user)
        self.assertIsInstance(detail.order.status, OrderStatus)
        self.assertIs(detail.order.status, OrderStatus.PENDING_ACCEPT)
        self.assertIsInstance(detail.order.total_amount, Money)
        self.assertIs(detail.order.payment_status, PaymentStatus.PAID)
        self.assertIsNotNone(detail.payment)
        self.assertEqual(detail.payment.channel, "微信支付")
        self.assertEqual(len(detail.items), 1)
        self.assertEqual(detail.items[0].dish_name, "香辣牛肉面")
        self.assertEqual(self.client.cart.list_carts("u_cust"), [])

    def test_full_delivery_flow(self) -> None:
        order_no = self._place_order()
        merchant = ApiClient(self.server.base_url)
        courier = ApiClient(self.server.base_url)
        try:
            merchant_user = merchant.auth.login(
                "merchant1", "123456", UserRole.MERCHANT
            )
            merchant.order.accept_order(merchant_user, order_no)
            task = merchant.order.mark_ready(
                merchant_user, order_no, AllocationMethod.GRAB
            )
            self.assertIs(task.status, DeliveryStatus.UNASSIGNED)
            courier_user = courier.auth.login(
                "courier1", "123456", UserRole.COURIER
            )
            board = courier.delivery.board(courier_user)
            self.assertIn(order_no, [item.order.order_no for item in board])
            courier.delivery.grab(courier_user, order_no)
            courier.delivery.pickup(courier_user, order_no)
            self.assertIs(
                self.client.order.get_detail(order_no, self.client.user).order.status,
                OrderStatus.DELIVERING,
            )
            courier.delivery.deliver(courier_user, order_no)
            detail = self.client.order.get_detail(order_no, self.client.user)
            self.assertIs(detail.order.status, OrderStatus.COMPLETED)
            self.assertIsNotNone(detail.delivery)
            self.assertIs(detail.delivery.status, DeliveryStatus.COMPLETED)
        finally:
            merchant.close()
            courier.close()

    def test_cancel_refund_and_stats(self) -> None:
        order_no = self._place_order()
        self.client.order.cancel_order(self.client.user, order_no, "测试取消")
        detail = self.client.order.get_detail(order_no, self.client.user)
        self.assertIs(detail.order.status, OrderStatus.CANCELLED)
        self.assertIs(detail.order.payment_status, PaymentStatus.REFUNDED)
        self.assertIs(detail.order.refund_status, RefundStatus.REFUNDED)
        admin = ApiClient(self.server.base_url)
        try:
            admin.auth.login("admin", "123456", UserRole.ADMIN)
            summary = admin.stats.summary(*admin.stats.default_range(1))
            self.assertGreaterEqual(summary.refund_count, 1)
        finally:
            admin.close()


class ApiAuthorizationTest(ApiTestCase):
    def test_customer_cannot_call_admin_api(self) -> None:
        self.login_api("customer1", UserRole.CUSTOMER)
        with self.assertRaises(PermissionDeniedError):
            self.client.admin.list_stores()
        with self.assertRaises(PermissionDeniedError):
            self.client.stats.summary("2026-01-01", "2026-01-31")

    def test_merchant_cannot_view_other_store_orders(self) -> None:
        self.login_api("merchant1", UserRole.MERCHANT)
        with self.assertRaises(PermissionDeniedError):
            self.client.order.list_store_orders(self.client.user, "s2")

    def test_delete_dish_requires_merchant(self) -> None:
        self.login_api("customer1", UserRole.CUSTOMER)
        with self.assertRaises(PermissionDeniedError):
            self.client.catalog.delete_dish(self.client.user, "d1")
        self.login_api("merchant1", UserRole.MERCHANT)
        self.client.catalog.delete_dish(self.client.user, "d1")
        with self.assertRaises(NotFoundError):
            self.client.catalog.get_dish("d1")

    def test_unknown_service_and_private_method(self) -> None:
        self.login_api("customer1", UserRole.CUSTOMER)
        with self.assertRaises(NotFoundError):
            self.client.rpc("missing", "anything")
        with self.assertRaises(PermissionDeniedError):
            self.client.rpc("catalog", "_owned_store", "u_mer", "s1")
        with self.assertRaises(PermissionDeniedError):
            self.client.rpc("order", "complete_order", "SO000001", self.client.user)
        with self.assertRaises(PermissionDeniedError):
            self.client.rpc("orders", "search")

    def test_identity_arguments_are_forced_to_current_user(self) -> None:
        self.login_api("customer1", UserRole.CUSTOMER)
        # a3 属于 customer2；即使客户端伪造 customer_id，后端也会改回当前用户
        with self.assertRaises(NotFoundError):
            self.client.account.get("a3", "u_cust")
        address = self.client.account.get("a1", "u_cust")
        self.assertEqual(address.address_id, "a1")


class ApiAdministrationTest(ApiTestCase):
    def test_admin_supervision_and_counts(self) -> None:
        self.login_api("admin", UserRole.ADMIN)
        stores = self.client.admin.list_stores()
        self.assertTrue(stores)
        store = self.client.admin.supervise_store(
            self.client.user,
            "s1",
            SupervisionAction.SUSPEND,
            "接口测试",
        )
        self.assertEqual(store.store_id, "s1")
        logs = self.client.admin.list_logs(keyword="川味")
        self.assertTrue(logs)

    def test_merchant_counts_are_enums(self) -> None:
        self.login_api("merchant1", UserRole.MERCHANT)
        self.client.order.accept_order(self.client.user, self._make_pending_order())
        # 这里只验证计数返回的字典键能还原成枚举
        counts = self.client.order.counts_for_store("s1")
        self.assertTrue(all(isinstance(key, OrderStatus) for key in counts))

    def _make_pending_order(self) -> str:
        customer = ApiClient(self.server.base_url)
        try:
            customer_user = customer.auth.login(
                "customer1", "123456", UserRole.CUSTOMER
            )
            cart = customer.cart.add_dish("u_cust", "d1", 1)
            order = customer.order.place_order(
                customer_user, cart.cart_id, "a1", "", "微信支付", True
            )
            return order.order_no
        finally:
            customer.close()


class ApiRegistrationTest(ApiTestCase):
    def _post(self, path: str, payload: dict) -> dict:
        request = urllib.request.Request(
            f"{self.server.base_url}{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            self.assertEqual(response.status, 200)
            return json.loads(response.read().decode("utf-8"))

    def test_customer_register_returns_working_token(self) -> None:
        data = self._post(
            "/api/register",
            {
                "account": "api_guest",
                "password": "secret1",
                "name": "接口顾客",
                "phone": "13800000090",
            },
        )
        self.assertEqual(data["user"]["role"]["value"], "顾客")
        client = ApiClient(self.server.base_url)
        try:
            client.token = data["token"]
            self.assertTrue(client.catalog.list_stores())
        finally:
            client.close()

    def test_merchant_apply_and_admin_approval(self) -> None:
        data = self._post(
            "/api/apply",
            {
                "account": "api_shop",
                "password": "secret1",
                "name": "接口店主",
                "phone": "13800000091",
                "role": "商家",
            },
        )
        self.assertEqual(data["status"], "pending")
        self.assertNotIn("password_hash", data["request"])
        request_id = data["request"]["request_id"]

        self.login_api("admin", UserRole.ADMIN)
        user = self.client.registration.approve_request(
            self.client.user, request_id
        )
        self.assertEqual(user.role, UserRole.MERCHANT)

        merchant = ApiClient(self.server.base_url)
        try:
            login = merchant.auth.login("api_shop", "secret1", UserRole.MERCHANT)
            self.assertEqual(login.user_id, user.user_id)
        finally:
            merchant.close()

    def test_admin_can_create_admin_directly(self) -> None:
        self.login_api("admin", UserRole.ADMIN)
        user = self.client.registration.create_admin_account(
            self.client.user,
            "api_admin3",
            "secret1",
            "接口管理员",
            "13800000089",
        )
        self.assertEqual(user.role, UserRole.ADMIN)
        created = ApiClient(self.server.base_url)
        try:
            login = created.auth.login(
                "api_admin3", "secret1", UserRole.ADMIN
            )
            self.assertEqual(login.user_id, user.user_id)
        finally:
            created.close()


class ApiApprovalTest(ApiTestCase):
    """资料变更必须走审核接口，旧的直接保存接口已关闭。"""

    def test_store_update_goes_through_approval(self) -> None:
        merchant = self.login_api("merchant1", UserRole.MERCHANT)
        with self.assertRaises(PermissionDeniedError):
            merchant.catalog.update_store(
                merchant.user,
                "s1",
                "绕过审核",
                "",
                "",
                "朝阳区建国路 1 号",
                "朝阳区",
                "建国路片区",
                0,
                0,
                "",
            )

        request = merchant.approval.submit_store_change(
            merchant.user,
            "s1",
            "审核后的店名",
            "10:00-22:00",
            "010-1",
            "海淀区中关村大街 9 号",
            "海淀区",
            "中关村片区",
            116.316,
            39.983,
            "审核通过后生效。",
        )
        self.assertIs(request.status, ProfileChangeStatus.PENDING)

        admin = ApiClient(self.server.base_url)
        try:
            admin.login("admin", "123456", UserRole.ADMIN)
            approved = admin.approval.approve_request(
                admin.user, request.request_id
            )
            self.assertIs(approved.status, ProfileChangeStatus.APPROVED)
        finally:
            admin.close()

        store = merchant.catalog.get_store("s1")
        self.assertEqual(store.name, "审核后的店名")
        self.assertEqual(store.area_name, "中关村片区")
        ranges = merchant.catalog.list_ranges("s1")
        self.assertEqual(ranges[0].region_code, "海淀区")
        self.assertEqual(ranges[0].area_name, "中关村片区")


class ApiAccountDeactivationTest(ApiTestCase):
    def test_deactivated_account_cannot_use_existing_token(self) -> None:
        customer = self.login_api("customer1", UserRole.CUSTOMER)
        admin = ApiClient(self.server.base_url)
        try:
            admin.login("admin", "123456", UserRole.ADMIN)
            admin.admin.deactivate_user(
                admin.user, self.customer.user_id, "接口测试注销"
            )
            with self.assertRaises(AuthenticationError):
                customer.account.list_addresses(customer.user.user_id)
            blocked = ApiClient(self.server.base_url)
            try:
                with self.assertRaises(AuthenticationError):
                    blocked.auth.login("customer1", "123456", UserRole.CUSTOMER)
            finally:
                blocked.close()
            admin.admin.reactivate_user(admin.user, self.customer.user_id)
        finally:
            admin.close()
        self.assertTrue(customer.account.list_addresses(customer.user.user_id) is not None)


class ApiSingleSessionTest(ApiTestCase):
    def test_new_login_invalidates_previous_session(self) -> None:
        first = self.login_api("customer1", UserRole.CUSTOMER)
        second = ApiClient(self.server.base_url)
        try:
            second.auth.login("customer1", "123456", UserRole.CUSTOMER)
            with self.assertRaises(AuthenticationError):
                first.account.list_addresses(first.user.user_id)
            self.assertTrue(
                second.account.list_addresses(second.user.user_id) is not None
            )
        finally:
            second.close()


if __name__ == "__main__":
    unittest.main()
