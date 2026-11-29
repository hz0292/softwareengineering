"""独立用户行为仿真测试（开发工具，不属于交付程序本体）。

脚本会在临时数据库上启动一个独立后端，然后用 HTTP 客户端模拟
顾客、商家、骑手、平台管理员四类用户，覆盖正常流程与异常分支：

- 顾客：浏览店铺、进店选菜、购物车、试算、下单、支付、取消、地址管理
- 商家：接单、出餐、指派/抢单、拒单退款、菜品增删改、营业状态
- 骑手：抢单、取餐、送达、配送失败重派、配送失败退款、单任务限制
- 管理员：店铺/菜品监管、统计、日志、入驻审批、创建管理员
- 安全：未登录、角色越权、跨商家/跨顾客访问、白名单、令牌失效
- 并发：两名骑手同时抢同一订单，只允许一人成功

用法::

    python scripts/simulate_users.py

脚本使用随机端口和临时数据库，不会修改 ``data/app.db``。
"""

from __future__ import annotations

# pylint: disable=wrong-import-position
import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path
from tempfile import gettempdir
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

from backend.server import ApiServer
from backend.services.container import ServiceContainer
from frontend.api_client import ApiClient
from shared.domain.enums import (
    AccountRequestStatus,
    AllocationMethod,
    BusinessStatus,
    DeliveryStatus,
    DishSupervisionAction,
    OrderStatus,
    PaymentStatus,
    RefundAction,
    RefundStatus,
    ShelfStatus,
    SupervisionAction,
    UserRole,
)
from shared.domain.exceptions import (
    AuthenticationError,
    ConcurrentUpdateError,
    DomainError,
    NotFoundError,
    PermissionDeniedError,
    StoreUnavailableError,
    ValidationError,
)
from shared.domain.money import Money
from shared.wire import decode

PASSWORD = "sim123456"
PHONE = "13800001234"


class UserSimulation:
    """在独立后端上执行全部用户场景。"""

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url
        self.checks = 0
        self.failed: list[tuple[str, str]] = []
        self._clients: list[ApiClient] = []
        self._admin_client: ApiClient | None = None

    # ---------- 基础设施 ----------

    def _login(self, account: str, password: str, role: UserRole) -> ApiClient:
        client = ApiClient(self.base_url)
        client.login(account, password, role)
        self._clients.append(client)
        return client

    def _admin(self) -> ApiClient:
        if self._admin_client is None:
            self._admin_client = self._login("admin", "123456", UserRole.ADMIN)
        return self._admin_client

    def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        request = urllib.request.Request(
            self.base_url + path,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json; charset=utf-8"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))

    def _register_customer(self, account: str, name: str) -> ApiClient:
        self._post(
            "/api/register",
            {"account": account, "password": PASSWORD, "name": name, "phone": PHONE},
        )
        return self._login(account, PASSWORD, UserRole.CUSTOMER)

    def _apply(self, account: str, role: UserRole, name: str) -> Any:
        payload = self._post(
            "/api/apply",
            {
                "account": account,
                "password": PASSWORD,
                "name": name,
                "phone": PHONE,
                "role": role.value,
            },
        )
        return decode(payload["request"])

    def _new_courier(self, tag: str) -> ApiClient:
        account = f"sim_courier_{tag}"
        request = self._apply(account, UserRole.COURIER, f"仿真骑手{tag}")
        admin = self._admin()
        admin.registration.approve_request(admin.user, request.request_id)
        return self._login(account, PASSWORD, UserRole.COURIER)

    def _place_order(
        self,
        customer: ApiClient,
        store_id: str,
        items: tuple[tuple[str, int], ...],
        *,
        auto_pay: bool = True,
    ) -> Any:
        cart = None
        for dish_id, quantity in items:
            cart = customer.cart.add_dish(
                customer.user.user_id, dish_id, quantity
            )
        if cart is None:
            raise AssertionError("下单商品不能为空")
        address = customer.account.default_address(customer.user.user_id)
        if address is None:
            raise AssertionError("顾客缺少默认地址")
        order = customer.order.place_order(
            customer.user,
            cart.cart_id,
            address.address_id,
            "仿真下单",
            "微信支付",
            auto_pay=auto_pay,
        )
        if order.store_id != store_id:
            raise AssertionError(f"订单店铺应为 {store_id}，实际 {order.store_id}")
        return order

    def _make_ready(
        self,
        merchant: ApiClient,
        order_no: str,
        method: AllocationMethod = AllocationMethod.GRAB,
        courier_id: str | None = None,
    ) -> Any:
        merchant.order.accept_order(merchant.user, order_no)
        return merchant.order.mark_ready(
            merchant.user, order_no, method, courier_id
        )

    # ---------- 断言 ----------

    def _check(self, label: str, condition: bool) -> None:
        if not condition:
            raise AssertionError(label)
        self.checks += 1

    def _check_equal(self, label: str, actual: Any, expected: Any) -> None:
        self._check(f"{label}（期望 {expected!r}，实际 {actual!r}）", actual == expected)

    def _check_sold_out_last(self, dishes: list[Any], label: str) -> None:
        flags = [dish.sold_out for dish in dishes]
        self._check(label, flags == sorted(flags))

    def _expect(
        self, error_type: type[Exception], action: Callable[[], Any], label: str
    ) -> None:
        try:
            action()
        except error_type:
            self.checks += 1
            return
        except DomainError as error:
            raise AssertionError(
                f"{label}：期望 {error_type.__name__}，实际 {type(error).__name__}"
            ) from error
        raise AssertionError(f"{label}：未抛出 {error_type.__name__}")

    def _expect_http(
        self, path: str, payload: dict[str, Any], status: int, label: str
    ) -> None:
        try:
            self._post(path, payload)
        except urllib.error.HTTPError as error:
            self._check(f"{label}（HTTP {error.code}）", error.code == status)
            error.close()
            return
        raise AssertionError(f"{label}：未返回 HTTP {status}")

    # ---------- 场景 ----------

    def scenario_customer_order(self) -> None:
        customer = self._login("customer1", "123456", UserRole.CUSTOMER)
        stores = customer.catalog.list_stores()
        self._check("至少 5 家店铺", len(stores) >= 5)
        self._check("营业中店铺排在前面", stores[0].status is BusinessStatus.OPEN)
        self._check("非营业店铺排在最后", stores[-1].status is not BusinessStatus.OPEN)

        self._check("店铺存在", customer.catalog.get_store("s1").store_id == "s1")
        self._check("店铺有分类", bool(customer.catalog.list_categories("s1")))
        dishes = customer.catalog.search_dishes(store_id="s1")
        self._check("店铺有菜品", len(dishes) >= 5)
        self._check("菜品均属于该店", all(item.store_id == "s1" for item in dishes))
        self._check_sold_out_last(dishes, "售罄菜品排在最后")

        cart = customer.cart.add_dish(customer.user.user_id, "d1", 2)
        customer.cart.add_dish(customer.user.user_id, "d2", 1)
        lines = customer.cart.lines(cart.cart_id)
        self._check_equal("购物车合并为两行", len(lines), 2)
        self._check_equal("购物车数量合计", sum(line.quantity for line in lines), 3)

        address = customer.account.default_address(customer.user.user_id)
        self._check("顾客有默认地址", address is not None)
        quote = customer.cart.quote(
            customer.user.user_id, cart.cart_id, address.address_id
        )
        self._check("试算可提交", quote.can_submit)
        self._check_equal("商品金额为 60 元", quote.goods_amount.cents, 6000)
        self._check(
            "总额等于商品金额加配送费",
            quote.total_amount == quote.goods_amount + quote.delivery_fee,
        )

        order = customer.order.place_order(
            customer.user,
            cart.cart_id,
            address.address_id,
            "少辣",
            "微信支付",
            auto_pay=False,
        )
        self._check("下单后待接单", order.status is OrderStatus.PENDING_ACCEPT)
        self._check("下单后未支付", order.payment_status is PaymentStatus.UNPAID)
        customer.order.pay_order(customer.user, order.order_no, "微信支付")
        detail = customer.order.get_detail(order.order_no, customer.user)
        self._check("支付成功", detail.order.payment_status is PaymentStatus.PAID)
        self._check_equal("订单明细两行", len(detail.items), 2)
        self._check("存在状态流水", bool(detail.status_changes))
        listed = customer.order.list_customer_orders(customer.user)
        self._check(
            "订单出现在我的订单", any(item.order_no == order.order_no for item in listed)
        )
        self._check("订单号格式正确", order.order_no.startswith("SO"))

    def scenario_merchant_flow(self) -> None:
        customer = self._login("customer1", "123456", UserRole.CUSTOMER)
        merchant = self._login("merchant1", "123456", UserRole.MERCHANT)
        order = self._place_order(customer, "s1", (("d1", 1),))

        store_orders = merchant.order.list_store_orders(merchant.user, "s1")
        self._check(
            "商家能看到新订单",
            any(item.order_no == order.order_no for item in store_orders),
        )
        merchant.order.accept_order(merchant.user, order.order_no)
        detail = merchant.order.get_detail(order.order_no, merchant.user)
        self._check("接单后进入备餐", detail.order.status is OrderStatus.PREPARING)

        task = merchant.order.mark_ready(
            merchant.user, order.order_no, AllocationMethod.GRAB
        )
        self._check("出餐后生成待抢单任务", task.status is DeliveryStatus.UNASSIGNED)
        detail = merchant.order.get_detail(order.order_no, merchant.user)
        self._check("出餐后待配送", detail.order.status is OrderStatus.PENDING_DELIVERY)
        counts = merchant.order.counts_for_store("s1")
        self._check(
            "商家订单计数包含待配送",
            counts.get(OrderStatus.PENDING_DELIVERY, 0) >= 1,
        )

        rejected = self._place_order(customer, "s1", (("d2", 1),))
        merchant.order.reject_order(merchant.user, rejected.order_no, "食材售罄")
        rejected_detail = merchant.order.get_detail(rejected.order_no, merchant.user)
        self._check("拒单后订单取消", rejected_detail.order.status is OrderStatus.CANCELLED)
        self._check(
            "拒单后自动退款",
            rejected_detail.order.payment_status is PaymentStatus.REFUNDED,
        )
        self._check(
            "拒单生成退款记录",
            rejected_detail.refund is not None
            and rejected_detail.refund.status is RefundStatus.REFUNDED,
        )

    def scenario_courier_delivery(self) -> None:
        customer = self._login("customer1", "123456", UserRole.CUSTOMER)
        merchant = self._login("merchant1", "123456", UserRole.MERCHANT)
        courier = self._login("courier1", "123456", UserRole.COURIER)

        order = self._place_order(customer, "s1", (("d1", 1),))
        self._make_ready(merchant, order.order_no)
        board = courier.delivery.board(courier.user)
        self._check(
            "抢单大厅展示新订单",
            any(item.order.order_no == order.order_no for item in board),
        )
        self._check("抢单大厅计数大于零", courier.delivery.open_count() >= 1)

        courier.delivery.grab(courier.user, order.order_no)
        tasks = courier.delivery.my_tasks(courier.user)
        mine = [item for item in tasks if item.order.order_no == order.order_no]
        self._check("任务进入我的配送任务", bool(mine))
        self._check_equal("抢单后待取餐", mine[0].task.status, DeliveryStatus.PENDING_PICKUP)

        courier.delivery.pickup(courier.user, order.order_no)
        detail = courier.order.get_detail(order.order_no, courier.user)
        self._check("取餐后配送中", detail.order.status is OrderStatus.DELIVERING)
        courier.delivery.deliver(courier.user, order.order_no)
        detail = courier.order.get_detail(order.order_no, courier.user)
        self._check("送达后订单完成", detail.order.status is OrderStatus.COMPLETED)
        self._check(
            "送达后任务完成",
            detail.delivery is not None
            and detail.delivery.status is DeliveryStatus.COMPLETED,
        )
        self._check("完成时间已写入", detail.order.completed_at is not None)

        failed = self._place_order(customer, "s1", (("d2", 1),))
        self._make_ready(merchant, failed.order_no)
        courier.delivery.grab(courier.user, failed.order_no)
        courier.delivery.pickup(courier.user, failed.order_no)
        courier.delivery.fail(
            courier.user, failed.order_no, "车辆故障", RefundAction.REDISPATCH
        )
        failed_detail = courier.order.get_detail(failed.order_no, courier.user)
        self._check(
            "配送失败后回到待配送",
            failed_detail.order.status is OrderStatus.PENDING_DELIVERY,
        )
        self._check(
            "重派后生成新的待抢单任务",
            failed_detail.delivery is not None
            and failed_detail.delivery.status is DeliveryStatus.UNASSIGNED,
        )
        self._check(
            "重派后重新出现在抢单大厅",
            any(
                item.order.order_no == failed.order_no
                for item in courier.delivery.board(courier.user)
            ),
        )
        courier.delivery.grab(courier.user, failed.order_no)
        courier.delivery.pickup(courier.user, failed.order_no)
        courier.delivery.deliver(courier.user, failed.order_no)
        self._check(
            "重派订单最终送达",
            courier.order.get_detail(failed.order_no, courier.user).order.status
            is OrderStatus.COMPLETED,
        )

        refunded = self._place_order(customer, "s1", (("d5", 1),))
        self._make_ready(merchant, refunded.order_no)
        courier.delivery.grab(courier.user, refunded.order_no)
        courier.delivery.pickup(courier.user, refunded.order_no)
        courier.delivery.fail(
            courier.user, refunded.order_no, "顾客拒收", RefundAction.CANCEL_REFUND
        )
        refunded_detail = courier.order.get_detail(refunded.order_no, courier.user)
        self._check(
            "配送失败可选择取消退款",
            refunded_detail.order.status is OrderStatus.CANCELLED
            and refunded_detail.order.payment_status is PaymentStatus.REFUNDED,
        )

    def scenario_single_active_task(self) -> None:
        customer = self._login("customer1", "123456", UserRole.CUSTOMER)
        merchant = self._login("merchant1", "123456", UserRole.MERCHANT)
        courier = self._new_courier("limit")

        first = self._place_order(customer, "s1", (("d1", 1),))
        second = self._place_order(customer, "s1", (("d2", 1),))
        self._make_ready(merchant, first.order_no)
        self._make_ready(merchant, second.order_no)

        courier.delivery.grab(courier.user, first.order_no)
        self._expect(
            ValidationError,
            lambda: courier.delivery.grab(courier.user, second.order_no),
            "已有进行中任务时不能再抢单",
        )
        courier.delivery.pickup(courier.user, first.order_no)
        courier.delivery.deliver(courier.user, first.order_no)
        courier.delivery.grab(courier.user, second.order_no)
        courier.delivery.pickup(courier.user, second.order_no)
        courier.delivery.deliver(courier.user, second.order_no)
        self._check(
            "完成前一单后可以继续接单",
            courier.order.get_detail(second.order_no, courier.user).order.status
            is OrderStatus.COMPLETED,
        )

    def scenario_dish_management(self) -> None:
        merchant = self._login("merchant1", "123456", UserRole.MERCHANT)
        customer = self._login("customer1", "123456", UserRole.CUSTOMER)
        category_id = customer.catalog.list_categories("s1")[0].category_id

        self._expect(
            ValidationError,
            lambda: merchant.catalog.save_dish(
                merchant.user,
                "s1",
                category_id,
                "仿" * 31,
                Money.from_yuan("12.50"),
                "名称超长",
                ShelfStatus.ON_SHELF,
            ),
            "菜品名称超过 30 字被拒绝",
        )

        dish = merchant.catalog.save_dish(
            merchant.user,
            "s1",
            category_id,
            "仿" * 30,
            Money.from_yuan("12.50"),
            "仿真脚本创建",
            ShelfStatus.ON_SHELF,
        )
        self._check_equal("菜品名称最多 30 字", len(dish.name), 30)
        listed = merchant.catalog.list_merchant_dishes(
            merchant.user.user_id, "s1"
        )
        self._check("新菜品出现在商家列表", any(item.dish_id == dish.dish_id for item in listed))

        updated = merchant.catalog.save_dish(
            merchant.user,
            "s1",
            category_id,
            dish.name,
            Money.from_yuan("15.00"),
            "仿真脚本修改",
            ShelfStatus.ON_SHELF,
            dish.dish_id,
        )
        self._check_equal("菜品价格可修改", updated.price.cents, 1500)

        merchant.catalog.set_dish_sold_out(merchant.user, dish.dish_id, True)
        search = customer.catalog.search_dishes(store_id="s1")
        sold_out = [item for item in search if item.dish_id == dish.dish_id]
        self._check("售罄菜品仍在列表", bool(sold_out))
        self._check("售罄标记生效", sold_out[0].sold_out)
        self._check_sold_out_last(search, "售罄菜品自动排到最后")
        self._expect(
            ValidationError,
            lambda: customer.cart.add_dish(customer.user.user_id, dish.dish_id, 1),
            "售罄菜品不能加入购物车",
        )

        merchant.catalog.set_dish_sold_out(merchant.user, dish.dish_id, False)
        merchant.catalog.set_dish_shelf(
            merchant.user, dish.dish_id, ShelfStatus.OFF_SHELF
        )
        search = customer.catalog.search_dishes(store_id="s1")
        self._check(
            "下架菜品不出现在顾客端",
            all(item.dish_id != dish.dish_id for item in search),
        )
        off_shelf = merchant.catalog.list_merchant_dishes(
            merchant.user.user_id, "s1", shelf_status=ShelfStatus.OFF_SHELF
        )
        self._check("商家可筛选下架菜品", any(item.dish_id == dish.dish_id for item in off_shelf))

        merchant.catalog.delete_dish(merchant.user, dish.dish_id)
        self._expect(
            NotFoundError,
            lambda: merchant.catalog.get_dish(dish.dish_id),
            "删除后菜品不可查询",
        )

    def scenario_store_status(self) -> None:
        customer = self._login("customer1", "123456", UserRole.CUSTOMER)
        merchant = self._login("merchant2", "123456", UserRole.MERCHANT)
        merchant.catalog.set_business_status(
            merchant.user, "s2", BusinessStatus.SUSPENDED
        )
        try:
            self._expect(
                StoreUnavailableError,
                lambda: customer.cart.add_dish(customer.user.user_id, "d7", 1),
                "暂停营业店铺不能加购",
            )
            stores = customer.catalog.list_stores()
            flags = [store.status is BusinessStatus.OPEN for store in stores]
            self._check("暂停营业店铺排在营业店铺之后", flags == sorted(flags, reverse=True))
        finally:
            merchant.catalog.set_business_status(
                merchant.user, "s2", BusinessStatus.OPEN
            )
        customer.cart.add_dish(customer.user.user_id, "d7", 1)
        self._check("恢复营业后可以加购", True)

    def scenario_admin_supervision(self) -> None:
        admin = self._admin()
        customer = self._login("customer1", "123456", UserRole.CUSTOMER)

        admin.admin.supervise_dish(
            admin.user, "d2", DishSupervisionAction.OFF_SHELF, "仿真抽检"
        )
        try:
            search = customer.catalog.search_dishes(store_id="s1")
            self._check(
                "管理员下架后顾客端不可见",
                all(item.dish_id != "d2" for item in search),
            )
        finally:
            admin.admin.supervise_dish(
                admin.user, "d2", DishSupervisionAction.ON_SHELF, "整改完成"
            )
        search = customer.catalog.search_dishes(store_id="s1")
        self._check("恢复上架后顾客端可见", any(item.dish_id == "d2" for item in search))

        before = customer.catalog.get_store("s2").violation_count
        store = admin.admin.supervise_store(
            admin.user, "s2", SupervisionAction.SUSPEND, "仿真投诉"
        )
        self._check("管理员可暂停店铺", store.status is BusinessStatus.SUSPENDED)
        self._check_equal("违规次数加一", store.violation_count, before + 1)
        resumed = admin.admin.supervise_store(
            admin.user, "s2", SupervisionAction.RESUME, "整改完成"
        )
        self._check("管理员可恢复营业", resumed.status is BusinessStatus.OPEN)

        summary = admin.stats.summary(*admin.stats.default_range(30))
        self._check("统计包含订单", summary.order_count > 0)
        self._check("统计销售额非负", summary.sales_amount.cents >= 0)
        self._check("统计包含店铺排行", bool(summary.store_rankings))
        self._check("操作日志已记录", bool(admin.admin.list_logs()))
        self._check("管理员可查看全部店铺", len(admin.admin.list_stores()) >= 5)
        self._check("管理员可查看全部菜品", bool(admin.admin.list_dishes()))

    def scenario_registration(self) -> None:
        account = "sim_customer"
        self._post(
            "/api/register",
            {
                "account": account,
                "password": PASSWORD,
                "name": "仿真顾客",
                "phone": PHONE,
            },
        )
        customer = self._login(account, PASSWORD, UserRole.CUSTOMER)
        self._check("顾客自助注册成功", customer.user.role is UserRole.CUSTOMER)
        self._expect_http(
            "/api/register",
            {
                "account": account,
                "password": PASSWORD,
                "name": "重复顾客",
                "phone": PHONE,
            },
            400,
            "重复账号注册被拒绝",
        )

        request = self._apply("sim_merchant", UserRole.MERCHANT, "仿真商家")
        admin = self._admin()
        pending = admin.registration.list_requests(
            admin.user, AccountRequestStatus.PENDING.value
        )
        self._check(
            "管理员能看到待审批申请",
            any(item.request_id == request.request_id for item in pending),
        )
        approved = admin.registration.approve_request(admin.user, request.request_id)
        self._check("审批后角色为商家", approved.role is UserRole.MERCHANT)

        merchant = self._login("sim_merchant", PASSWORD, UserRole.MERCHANT)
        stores = merchant.catalog.merchant_stores(merchant.user.user_id)
        self._check_equal("新商家有一家默认店铺", len(stores), 1)
        self._check_equal("默认店铺区域为空", stores[0].region_code, "")
        self._check(
            "默认店铺经纬度为空",
            stores[0].longitude == 0.0 and stores[0].latitude == 0.0,
        )
        self._check("默认店铺有分类", bool(merchant.catalog.list_categories(stores[0].store_id)))

        rejected = self._apply("sim_rejected", UserRole.COURIER, "被拒骑手")
        admin.registration.reject_request(
            admin.user, rejected.request_id, "资料不完整"
        )
        self._expect(
            ValidationError,
            lambda: self._login("sim_rejected", PASSWORD, UserRole.COURIER),
            "被拒绝的申请不能登录",
        )

        admin.registration.create_admin_account(
            admin.user, "sim_admin", PASSWORD, "仿真管理员", "13800005678"
        )
        new_admin = self._login("sim_admin", PASSWORD, UserRole.ADMIN)
        self._check("管理员可直接创建管理员", new_admin.user.role is UserRole.ADMIN)
        self._expect(
            ValidationError,
            lambda: admin.registration.create_admin_account(
                admin.user, "sim_admin", PASSWORD, "重复管理员", "13800005679"
            ),
            "重复管理员账号被拒绝",
        )
        self._expect_http(
            "/api/apply",
            {
                "account": "sim_admin_apply",
                "password": PASSWORD,
                "name": "冒充管理员",
                "phone": PHONE,
                "role": UserRole.ADMIN.value,
            },
            400,
            "公开入口不能申请管理员",
        )

    def scenario_permissions(self) -> None:
        customer = self._login("customer1", "123456", UserRole.CUSTOMER)
        customer2 = self._login("customer2", "123456", UserRole.CUSTOMER)
        merchant2 = self._login("merchant2", "123456", UserRole.MERCHANT)

        self._expect(
            PermissionDeniedError,
            customer.admin.list_stores,
            "顾客不能访问管理接口",
        )
        self._expect(
            PermissionDeniedError,
            lambda: customer.rpc("auth", "login", "customer1", "123456"),
            "未开放的方法不能远程调用",
        )

        anonymous = ApiClient(self.base_url)
        self._clients.append(anonymous)
        self._expect(
            AuthenticationError,
            anonymous.catalog.list_stores,
            "未登录不能调用业务接口",
        )

        wrong = ApiClient(self.base_url)
        self._clients.append(wrong)
        self._expect(
            ValidationError,
            lambda: wrong.login("customer1", "wrong-password", UserRole.CUSTOMER),
            "错误密码不能登录",
        )

        mismatch = ApiClient(self.base_url)
        self._clients.append(mismatch)
        self._expect(
            PermissionDeniedError,
            lambda: mismatch.login("customer1", "123456", UserRole.MERCHANT),
            "角色不匹配不能登录",
        )

        self._expect(
            PermissionDeniedError,
            lambda: merchant2.order.list_store_orders(merchant2.user, "s1"),
            "商家不能查看其他店铺订单",
        )

        other_order = self._place_order(customer, "s1", (("d1", 1),))
        self._expect(
            PermissionDeniedError,
            lambda: customer2.order.get_detail(other_order.order_no, customer2.user),
            "顾客不能查看他人订单",
        )

        temporary = self._login("customer2", "123456", UserRole.CUSTOMER)
        temporary.logout()
        self._expect(
            AuthenticationError,
            temporary.catalog.list_stores,
            "退出后令牌失效",
        )

    def scenario_concurrent_grab(self) -> None:
        customer = self._login("customer1", "123456", UserRole.CUSTOMER)
        merchant = self._login("merchant1", "123456", UserRole.MERCHANT)
        first = self._new_courier("race_a")
        second = self._new_courier("race_b")

        order = self._place_order(customer, "s1", (("d1", 1),))
        self._make_ready(merchant, order.order_no)
        results: dict[str, str] = {}

        def grab(client: ApiClient) -> None:
            try:
                client.delivery.grab(client.user, order.order_no)
            except DomainError as error:
                results[client.user.account] = type(error).__name__
            else:
                results[client.user.account] = "ok"

        threads = [
            threading.Thread(target=grab, args=(client,))
            for client in (first, second)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=20)

        self._check_equal("两名骑手都完成了请求", len(results), 2)
        winners = [name for name, value in results.items() if value == "ok"]
        self._check_equal("并发抢单只有一人成功", len(winners), 1)
        loser = [value for value in results.values() if value != "ok"]
        self._check_equal("失败方得到并发冲突", loser[0], ConcurrentUpdateError.__name__)

        winner = first if results[first.user.account] == "ok" else second
        winner.delivery.pickup(winner.user, order.order_no)
        winner.delivery.deliver(winner.user, order.order_no)
        self._check(
            "抢单成功的骑手可完成配送",
            winner.order.get_detail(order.order_no, winner.user).order.status
            is OrderStatus.COMPLETED,
        )

    def scenario_address_book(self) -> None:
        customer = self._register_customer("sim_addr", "仿真地址用户")
        self._check(
            "新顾客默认没有地址",
            not customer.account.list_addresses(customer.user.user_id),
        )
        first = customer.account.add_address(
            customer.user.user_id,
            "仿真联系人",
            "13800001111",
            "仿真路 1 号",
            "朝阳区",
            116.4,
            39.9,
            True,
        )
        self._check("新增地址默认为默认地址", first.is_default)
        self._check_equal(
            "地址列表有一条",
            len(customer.account.list_addresses(customer.user.user_id)),
            1,
        )
        cart = customer.cart.add_dish(customer.user.user_id, "d1", 1)
        quote = customer.cart.quote(customer.user.user_id, cart.cart_id, first.address_id)
        self._check("新地址可用于试算", quote.can_submit and quote.address_ok)

        second = customer.account.add_address(
            customer.user.user_id,
            "备用联系人",
            "13800002222",
            "仿真路 2 号",
            "朝阳区",
            116.41,
            39.91,
            False,
        )
        customer.account.set_default(customer.user.user_id, second.address_id)
        default = customer.account.default_address(customer.user.user_id)
        self._check_equal("默认地址可切换", default.address_id, second.address_id)

        updated = customer.account.update_address(
            customer.user.user_id,
            second.address_id,
            "新联系人",
            "13800003333",
            "仿真路 3 号",
            "朝阳区",
            116.42,
            39.92,
            True,
        )
        self._check_equal("地址可以修改", updated.contact, "新联系人")
        customer.account.delete_address(customer.user.user_id, first.address_id)
        self._check_equal(
            "地址可以删除",
            len(customer.account.list_addresses(customer.user.user_id)),
            1,
        )

    def scenario_password(self) -> None:
        customer = self._register_customer("sim_pwd", "仿真改密用户")
        customer.auth.change_password(customer.user, PASSWORD, "newpass123")
        updated = self._login("sim_pwd", "newpass123", UserRole.CUSTOMER)
        self._check("新密码可以登录", updated.user.account == "sim_pwd")

        old = ApiClient(self.base_url)
        self._clients.append(old)
        self._expect(
            ValidationError,
            lambda: old.login("sim_pwd", PASSWORD, UserRole.CUSTOMER),
            "旧密码不能登录",
        )
        updated.auth.change_password(updated.user, "newpass123", PASSWORD)
        self._login("sim_pwd", PASSWORD, UserRole.CUSTOMER)
        self._check("密码可以改回", True)

    def scenario_sorting(self) -> None:
        customer = self._login("customer1", "123456", UserRole.CUSTOMER)
        merchant = self._login("merchant1", "123456", UserRole.MERCHANT)
        merchant.catalog.set_dish_sold_out(merchant.user, "d5", True)
        try:
            for sort in ("default", "price", "sales"):
                dishes = customer.catalog.search_dishes(store_id="s1", sort=sort)
                self._check_sold_out_last(dishes, f"{sort} 排序下售罄菜品在最后")
        finally:
            merchant.catalog.set_dish_sold_out(merchant.user, "d5", False)
        stores = customer.catalog.list_stores()
        flags = [store.status is BusinessStatus.OPEN for store in stores]
        self._check("店铺排序营业中优先", flags == sorted(flags, reverse=True))

    # ---------- 运行 ----------

    def run(self) -> int:
        scenarios: list[tuple[str, Callable[[], None]]] = [
            ("顾客：浏览—选菜—购物车—下单—支付", self.scenario_customer_order),
            ("商家：接单—出餐—拒单退款", self.scenario_merchant_flow),
            ("骑手：抢单—取餐—送达—失败重派/退款", self.scenario_courier_delivery),
            ("骑手：同一时间只能有一个进行中任务", self.scenario_single_active_task),
            ("商家：菜品增删改与 30 字上限", self.scenario_dish_management),
            ("商家：营业状态影响顾客下单", self.scenario_store_status),
            ("管理员：店铺/菜品监管、统计与日志", self.scenario_admin_supervision),
            ("账号：注册、入驻审批、创建管理员", self.scenario_registration),
            ("安全：未登录、越权、跨店跨顾客访问", self.scenario_permissions),
            ("并发：两名骑手同时抢同一订单", self.scenario_concurrent_grab),
            ("顾客：地址簿增删改与默认地址", self.scenario_address_book),
            ("账号：修改密码与旧密码失效", self.scenario_password),
            ("排序：售罄菜品与暂停店铺置后", self.scenario_sorting),
        ]
        print("=== 用户行为仿真测试 ===")
        for name, scenario in scenarios:
            start = self.checks
            try:
                scenario()
            except (AssertionError, DomainError, urllib.error.HTTPError) as error:
                self.failed.append((name, str(error)))
                print(f"[FAIL] {name}（通过 {self.checks - start} 项断言）")
                print(f"       原因：{error}")
            else:
                print(f"[PASS] {name}（{self.checks - start} 项断言）")

        total = len(scenarios)
        passed = total - len(self.failed)
        print("-" * 60)
        print(f"场景：{passed}/{total} 通过，断言：{self.checks} 项通过")
        if self.failed:
            print("失败场景：")
            for name, reason in self.failed:
                print(f"- {name}: {reason}")
            return 1
        print("全部用户行为仿真通过")
        return 0

    def close(self) -> None:
        for client in self._clients:
            client.close()


def main() -> int:
    db_path = Path(gettempdir()) / "waimai_sim_users.db"
    if db_path.exists():
        db_path.unlink()
    container = ServiceContainer.create(db_path, reset=True)
    server = ApiServer(container, port=0)
    server.start_background()
    simulation = UserSimulation(server.base_url)
    try:
        return simulation.run()
    finally:
        simulation.close()
        server.shutdown()
        container.close()
        if db_path.exists():
            db_path.unlink()


if __name__ == "__main__":
    sys.exit(main())
