"""经营统计与平台监管测试。"""

from __future__ import annotations

import unittest
from datetime import date

from shared.domain.enums import (
    BusinessStatus,
    DishSupervisionAction,
    OrderStatus,
    ShelfStatus,
    SupervisionAction,
)
from shared.domain.exceptions import NotFoundError, PermissionDeniedError, ValidationError
from tests.base import ServiceTestCase


class StatsServiceTest(ServiceTestCase):
    def test_completed_order_summary_and_rankings(self) -> None:
        order = self.place_default_order(quantity=2)
        self.advance_to_delivery(order.order_no)
        self.complete_order(order.order_no)
        today = date.today().isoformat()
        summary = self.container.stats.summary(today, today)
        self.assertEqual(summary.order_count, 1)
        self.assertEqual(summary.valid_order_count, 1)
        self.assertEqual(summary.sales_amount.cents, 4700)
        self.assertEqual(summary.refund_count, 0)
        self.assertEqual(len(summary.store_rankings), 1)
        self.assertEqual(summary.store_rankings[0].store_id, "s1")
        self.assertEqual(summary.store_rankings[0].sales_amount.cents, 4700)
        self.assertEqual(summary.store_rankings[0].rank, 1)
        self.assertEqual(len(summary.dish_rankings), 1)
        self.assertEqual(summary.dish_rankings[0].dish_name, "香辣牛肉面")
        self.assertEqual(summary.dish_rankings[0].quantity, 2)

    def test_cancelled_order_counts_but_is_not_valid(self) -> None:
        completed = self.place_default_order()
        self.advance_to_delivery(completed.order_no)
        self.complete_order(completed.order_no)
        cancelled = self.place_default_order()
        self.container.order.cancel_order(self.customer, cancelled.order_no, "测试取消")
        today = date.today().isoformat()
        summary = self.container.stats.summary(today, today)
        self.assertEqual(summary.order_count, 2)
        self.assertEqual(summary.valid_order_count, 1)
        self.assertEqual(summary.sales_amount.cents, 2500)
        self.assertEqual(summary.refund_count, 1)

    def test_empty_range_returns_zero(self) -> None:
        summary = self.container.stats.summary("2000-01-01", "2000-01-02")
        self.assertEqual(summary.order_count, 0)
        self.assertEqual(summary.sales_amount.cents, 0)
        self.assertEqual(summary.store_rankings, [])
        self.assertEqual(summary.dish_rankings, [])

    def test_invalid_range(self) -> None:
        with self.assertRaises(ValidationError):
            self.container.stats.summary("2026-02-01", "2026-01-01")
        with self.assertRaises(ValidationError):
            self.container.stats.summary("2026/01/01", "2026-01-31")

    def test_default_range(self) -> None:
        start, end = self.container.stats.default_range(7)
        self.assertEqual(end, date.today().isoformat())
        self.assertLess(start, end)


class AdminSupervisionTest(ServiceTestCase):
    def test_suspend_and_resume_store(self) -> None:
        store = self.container.admin.supervise_store(
            self.admin, "s1", SupervisionAction.SUSPEND, "卫生检查不合格"
        )
        self.assertEqual(store.status, BusinessStatus.SUSPENDED)
        self.assertEqual(store.violation_count, 1)
        store = self.container.admin.supervise_store(
            self.admin, "s1", SupervisionAction.RESUME, "整改完成"
        )
        self.assertEqual(store.status, BusinessStatus.OPEN)
        self.assertEqual(store.violation_count, 1)

    def test_close_store_also_off_shelves_dishes(self) -> None:
        store = self.container.admin.supervise_store(
            self.admin, "s1", SupervisionAction.CLOSE, "多次违规"
        )
        self.assertEqual(store.status, BusinessStatus.CLOSED)
        self.assertEqual(store.violation_count, 1)
        dishes = self.container.dishes.list_by_store("s1")
        self.assertTrue(dishes)
        self.assertTrue(all(item.shelf_status is ShelfStatus.OFF_SHELF for item in dishes))

    def test_store_supervision_validation(self) -> None:
        with self.assertRaises(PermissionDeniedError):
            self.container.admin.supervise_store(
                self.merchant, "s1", SupervisionAction.SUSPEND, "x"
            )
        with self.assertRaises(ValidationError):
            self.container.admin.supervise_store(
                self.admin, "s1", SupervisionAction.SUSPEND, "  "
            )
        with self.assertRaises(NotFoundError):
            self.container.admin.supervise_store(
                self.admin, "missing", SupervisionAction.SUSPEND, "x"
            )

    def test_supervise_dish(self) -> None:
        dish = self.container.admin.supervise_dish(
            self.admin, "d1", DishSupervisionAction.OFF_SHELF, "抽检不合格"
        )
        self.assertEqual(dish.shelf_status, ShelfStatus.OFF_SHELF)
        dish = self.container.admin.supervise_dish(
            self.admin, "d1", DishSupervisionAction.ON_SHELF, "复检合格"
        )
        self.assertEqual(dish.shelf_status, ShelfStatus.ON_SHELF)
        with self.assertRaises(PermissionDeniedError):
            self.container.admin.supervise_dish(
                self.customer, "d1", DishSupervisionAction.OFF_SHELF, "x"
            )
        with self.assertRaises(ValidationError):
            self.container.admin.supervise_dish(
                self.admin, "d1", DishSupervisionAction.OFF_SHELF, ""
            )
        with self.assertRaises(NotFoundError):
            self.container.admin.supervise_dish(
                self.admin, "missing", DishSupervisionAction.OFF_SHELF, "x"
            )

    def test_list_stores_and_dishes(self) -> None:
        self.assertEqual(len(self.container.admin.list_stores()), 2)
        self.assertEqual(len(self.container.admin.list_stores("川味")), 1)
        self.assertEqual(len(self.container.admin.list_dishes()), 4)
        self.assertEqual(len(self.container.admin.list_dishes(store_id="s1")), 3)
        off_shelf = self.container.admin.list_dishes(shelf_status=ShelfStatus.OFF_SHELF)
        self.assertEqual([item.dish_id for item in off_shelf], ["d3"])

    def test_operation_logs(self) -> None:
        self.container.admin.supervise_store(
            self.admin, "s1", SupervisionAction.SUSPEND, "检查发现过期食材"
        )
        logs = self.container.admin.list_logs(keyword="川味")
        self.assertTrue(logs)
        self.assertEqual(logs[0].operator_id, self.admin.user_id)
        self.assertEqual(logs[0].action, SupervisionAction.SUSPEND.value)
        self.assertEqual(logs[0].reason, "检查发现过期食材")
        today = date.today().isoformat()
        self.assertTrue(self.container.admin.list_logs(date_from=today, date_to=today))
        self.assertEqual(
            self.container.admin.list_logs(date_from="2000-01-01", date_to="2000-01-02"),
            [],
        )


class AdminOrderSupervisionTest(ServiceTestCase):
    def test_admin_can_search_all_orders(self) -> None:
        order = self.place_default_order()
        orders = self.container.order.search_orders(self.admin, keyword=order.order_no)
        self.assertEqual(len(orders), 1)
        detail = self.container.order.get_detail(order.order_no, self.admin)
        self.assertEqual(detail.order.order_no, order.order_no)
        self.assertEqual(detail.order.status, OrderStatus.PENDING_ACCEPT)


if __name__ == "__main__":
    unittest.main()
