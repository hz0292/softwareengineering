"""测试基类：每个用例使用独立的临时 SQLite 数据库。"""

from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from shared.domain.enums import (
    AllocationMethod,
    BusinessStatus,
    OrderStatus,
    ShelfStatus,
    UserRole,
)
from shared.domain.models import (
    Address,
    Category,
    DeliveryRange,
    Dish,
    Store,
    User,
    now,
)
from shared.domain.money import Money
from shared.domain.security import hash_password
from backend.services.container import ServiceContainer

_PASSWORD_HASH = hash_password("123456")


class ServiceTestCase(unittest.TestCase):
    """提供最小业务夹具与常用操作。"""

    def setUp(self) -> None:
        self.temp_dir = TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test.db"
        self.container = ServiceContainer.create(self.db_path, seed=False)
        self._create_fixture()
        self.customer = self.login("customer1", UserRole.CUSTOMER)
        self.customer2 = self.login("customer2", UserRole.CUSTOMER)
        self.merchant = self.login("merchant1", UserRole.MERCHANT)
        self.merchant2 = self.login("merchant2", UserRole.MERCHANT)
        self.courier = self.login("courier1", UserRole.COURIER)
        self.courier2 = self.login("courier2", UserRole.COURIER)
        self.admin = self.login("admin", UserRole.ADMIN)
        self.admin2 = self.login("admin2", UserRole.ADMIN)

    def tearDown(self) -> None:
        self.container.close()
        self.temp_dir.cleanup()

    def login(self, account: str, role: UserRole) -> User:
        return self.container.auth.login(account, "123456", role)

    def _create_fixture(self) -> None:
        users = [
            ("u_cust", "customer1", "张伟", "13800000001", UserRole.CUSTOMER),
            ("u_cust2", "customer2", "李娜", "13900000002", UserRole.CUSTOMER),
            ("u_mer", "merchant1", "王强", "13700000011", UserRole.MERCHANT),
            ("u_mer2", "merchant2", "刘敏", "13700000012", UserRole.MERCHANT),
            ("u_cour", "courier1", "李明", "13600000021", UserRole.COURIER),
            ("u_cour2", "courier2", "王芳", "13600000022", UserRole.COURIER),
            ("u_admin", "admin", "赵敏", "13500000031", UserRole.ADMIN),
            ("u_admin2", "admin2", "钱进", "13500000032", UserRole.ADMIN),
        ]
        for user_id, account, name, phone, role in users:
            self.container.users.add(
                User(
                    user_id=user_id,
                    account=account,
                    name=name,
                    phone=phone,
                    role=role,
                    password_hash=_PASSWORD_HASH,
                    created_at=now(),
                )
            )
        self.container.addresses.add(
            Address(
                address_id="a1",
                customer_id="u_cust",
                contact="张伟",
                phone="13800000001",
                detail="朝阳区建国路88号 3单元1202",
                region_code="朝阳区",
                longitude=116.3975,
                latitude=39.9088,
                is_default=True,
            )
        )
        self.container.addresses.add(
            Address(
                address_id="a2",
                customer_id="u_cust",
                contact="张伟",
                phone="13800000001",
                detail="海淀区中关村大街1号",
                region_code="海淀区",
                longitude=116.3160,
                latitude=39.9830,
            )
        )
        self.container.addresses.add(
            Address(
                address_id="a3",
                customer_id="u_cust2",
                contact="李娜",
                phone="13900000002",
                detail="朝阳区建国路92号 1单元1101",
                region_code="朝阳区",
                longitude=116.4000,
                latitude=39.9095,
                is_default=True,
            )
        )
        self.container.stores.add(
            Store(
                store_id="s1",
                merchant_id="u_mer",
                name="川味小馆（建国路店）",
                business_hours="10:00-22:00",
                contact="010-88880001",
                status=BusinessStatus.OPEN,
                sales=0,
                address="朝阳区建国路88号 1层",
                region_code="朝阳区",
                longitude=116.3970,
                latitude=39.9080,
                description="川味家常菜",
            )
        )
        self.container.stores.add(
            Store(
                store_id="s2",
                merchant_id="u_mer2",
                name="一面之缘",
                business_hours="09:00-21:00",
                contact="010-88880002",
                status=BusinessStatus.OPEN,
                sales=0,
                address="朝阳区建国路92号",
                region_code="朝阳区",
                longitude=116.4000,
                latitude=39.9095,
                description="手工面食",
            )
        )
        self.container.categories.add(Category("c1", "s1", "主食", 1))
        self.container.categories.add(Category("c2", "s1", "饮品", 2))
        self.container.categories.add(Category("c3", "s2", "主食", 1))
        self.container.dishes.add(
            Dish(
                dish_id="d1",
                store_id="s1",
                category_id="c1",
                name="香辣牛肉面",
                price=Money.from_yuan("22.00"),
                sold_out=False,
                shelf_status=ShelfStatus.ON_SHELF,
                sales=100,
                description="微辣",
            )
        )
        self.container.dishes.add(
            Dish(
                dish_id="d2",
                store_id="s1",
                category_id="c2",
                name="冰美式咖啡",
                price=Money.from_yuan("15.00"),
                sold_out=True,
                shelf_status=ShelfStatus.ON_SHELF,
                sales=50,
                description="售罄示例",
            )
        )
        self.container.dishes.add(
            Dish(
                dish_id="d3",
                store_id="s1",
                category_id="c2",
                name="鲜榨橙汁",
                price=Money.from_yuan("12.00"),
                sold_out=False,
                shelf_status=ShelfStatus.OFF_SHELF,
                sales=30,
                description="已下架示例",
            )
        )
        self.container.dishes.add(
            Dish(
                dish_id="d4",
                store_id="s2",
                category_id="c3",
                name="黄焖鸡米饭",
                price=Money.from_yuan("23.00"),
                sold_out=False,
                shelf_status=ShelfStatus.ON_SHELF,
                sales=80,
                description="微辣",
            )
        )
        self.container.ranges.add(
            DeliveryRange("r1", "s1", "朝阳区", "建国路片区", 5.0)
        )
        self.container.ranges.add(
            DeliveryRange("r2", "s2", "朝阳区", "建国路片区", 5.0)
        )

    def add_to_cart(
        self,
        dish_id: str = "d1",
        quantity: int = 1,
        customer: User | None = None,
    ):
        customer = customer or self.customer
        return self.container.cart.add_dish(customer.user_id, dish_id, quantity)

    def place_default_order(
        self,
        dish_id: str = "d1",
        quantity: int = 1,
        address_id: str = "a1",
        customer: User | None = None,
        auto_pay: bool = True,
    ):
        customer = customer or self.customer
        cart = self.add_to_cart(dish_id, quantity, customer)
        return self.container.order.place_order(
            customer, cart.cart_id, address_id, "测试订单", "微信支付", auto_pay
        )

    def advance_to_preparing(self, order_no: str) -> None:
        self.container.order.accept_order(self.merchant, order_no)

    def advance_to_delivery(self, order_no: str, method=None, courier_id=None):
        self.advance_to_preparing(order_no)
        return self.container.order.mark_ready(
            self.merchant,
            order_no,
            method or AllocationMethod.GRAB,
            courier_id,
        )

    def complete_order(self, order_no: str) -> None:
        self.container.delivery.grab(self.courier, order_no)
        self.container.delivery.pickup(self.courier, order_no)
        self.container.delivery.deliver(self.courier, order_no)

    def order_status(self, order_no: str) -> OrderStatus:
        order = self.container.orders.get(order_no)
        assert order is not None
        return order.status
