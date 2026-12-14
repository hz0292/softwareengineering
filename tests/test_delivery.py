"""配送流程测试：抢单、取餐、送达、失败重派与退款。"""

from __future__ import annotations

import unittest

from shared.domain.enums import (
    AllocationMethod,
    DeliveryStatus,
    OrderStatus,
    PaymentStatus,
    RefundAction,
    RefundStatus,
)
from shared.domain.exceptions import (
    ConcurrentUpdateError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from tests.base import ServiceTestCase


class DeliveryBaseTest(ServiceTestCase):
    """提供「已出餐、开放抢单」的订单。"""

    def make_ready_order(self):
        order = self.place_default_order()
        self.container.order.accept_order(self.merchant, order.order_no)
        self.container.order.mark_ready(
            self.merchant, order.order_no, AllocationMethod.GRAB
        )
        return order

    def make_delivering_order(self, courier=None):
        courier = courier or self.courier
        order = self.make_ready_order()
        self.container.delivery.grab(courier, order.order_no)
        self.container.delivery.pickup(courier, order.order_no)
        return order


class DeliveryHallTest(DeliveryBaseTest):
    def test_board_contains_ready_order(self) -> None:
        order = self.make_ready_order()
        board = self.container.delivery.board(self.courier)
        self.assertEqual(len(board), 1)
        self.assertEqual(board[0].order.order_no, order.order_no)
        self.assertEqual(board[0].task.status, DeliveryStatus.UNASSIGNED)
        self.assertEqual(board[0].item_count, 1)
        self.assertEqual(board[0].customer_name, "张伟")

    def test_board_requires_courier(self) -> None:
        with self.assertRaises(PermissionDeniedError):
            self.container.delivery.board(self.customer)

    def test_board_filters_by_area_and_sorts(self) -> None:
        order = self.make_ready_order()
        self.assertEqual(self.container.delivery.list_areas(), ["朝阳区", "海淀区"])
        self.assertEqual(
            len(self.container.delivery.board(self.courier, area_code="朝阳区")), 1
        )
        self.assertEqual(
            self.container.delivery.board(self.courier, area_code="海淀区"), []
        )
        for sort in ("distance", "amount", "newest", "unknown"):
            self.assertEqual(
                self.container.delivery.board(self.courier, sort=sort)[0].order.order_no,
                order.order_no,
            )

    def test_list_areas_includes_registered_regions_without_tasks(self) -> None:
        self.make_ready_order()
        store = self.container.stores.get("s1")
        store.region_code = "姑苏区"
        self.container.stores.update_profile(store)
        self.assertIn("姑苏区", self.container.delivery.list_areas())
        self.assertEqual(
            self.container.delivery.board(self.courier, area_code="姑苏区"), []
        )

    def test_courier_with_active_task_cannot_be_deactivated(self) -> None:
        order = self.make_ready_order()
        self.container.delivery.grab(self.courier, order.order_no)
        with self.assertRaises(ValidationError):
            self.container.admin.deactivate_user(
                self.admin, self.courier.user_id, "骑手离职"
            )
        self.assertTrue(self.container.users.get(self.courier.user_id).is_active)

        self.container.delivery.pickup(self.courier, order.order_no)
        self.container.delivery.deliver(self.courier, order.order_no)
        deactivated = self.container.admin.deactivate_user(
            self.admin, self.courier.user_id, "任务结束后离职"
        )
        self.assertFalse(deactivated.is_active)


class GrabFlowTest(DeliveryBaseTest):
    def test_grab_transitions_order_and_task(self) -> None:
        order = self.make_ready_order()
        self.container.delivery.grab(self.courier, order.order_no)
        task = self.container.tasks.get_by_order(order.order_no)
        self.assertIsNotNone(task)
        self.assertEqual(task.courier_id, self.courier.user_id)
        self.assertEqual(task.status, DeliveryStatus.PENDING_PICKUP)
        self.assertEqual(self.order_status(order.order_no), OrderStatus.PENDING_PICKUP)
        self.assertEqual(self.container.delivery.board(self.courier), [])
        my_tasks = self.container.delivery.my_tasks(self.courier)
        self.assertEqual(len(my_tasks), 1)
        self.assertEqual(my_tasks[0].task.order_no, order.order_no)

    def test_only_one_courier_can_grab(self) -> None:
        order = self.make_ready_order()
        self.container.delivery.grab(self.courier, order.order_no)
        with self.assertRaises(ConcurrentUpdateError):
            self.container.delivery.grab(self.courier2, order.order_no)

    def test_grab_requires_courier_and_valid_task(self) -> None:
        order = self.make_ready_order()
        with self.assertRaises(PermissionDeniedError):
            self.container.delivery.grab(self.customer, order.order_no)
        with self.assertRaises(NotFoundError):
            self.container.delivery.grab(self.courier, "SO_MISSING")

    def test_grab_before_ready_is_rejected(self) -> None:
        order = self.place_default_order()
        with self.assertRaises(NotFoundError):
            self.container.delivery.grab(self.courier, order.order_no)

    def test_my_tasks_filter_by_status(self) -> None:
        order = self.make_ready_order()
        self.container.delivery.grab(self.courier, order.order_no)
        pending = self.container.delivery.my_tasks(
            self.courier, [DeliveryStatus.PENDING_PICKUP]
        )
        self.assertEqual(len(pending), 1)
        delivering = self.container.delivery.my_tasks(
            self.courier, [DeliveryStatus.DELIVERING]
        )
        self.assertEqual(delivering, [])

    def test_my_tasks_sorted_by_latest_activity(self) -> None:
        first = self.make_ready_order()
        self.container.delivery.grab(self.courier, first.order_no)
        self.container.delivery.pickup(self.courier, first.order_no)
        self.container.delivery.deliver(self.courier, first.order_no)
        second = self.make_ready_order()
        self.container.delivery.grab(self.courier, second.order_no)
        first_task = self.container.tasks.get_by_order(first.order_no)
        second_task = self.container.tasks.get_by_order(second.order_no)
        self.container.db.execute(
            "UPDATE delivery_tasks SET picked_at = ? WHERE task_id = ?",
            ("2026-01-01T09:00:00", first_task.task_id),
        )
        self.container.db.execute(
            "UPDATE delivery_tasks SET accepted_at = ? WHERE task_id = ?",
            ("2026-01-02T09:00:00", second_task.task_id),
        )
        tasks = self.container.delivery.my_tasks(self.courier)
        self.assertEqual(
            [item.task.order_no for item in tasks],
            [second.order_no, first.order_no],
        )


class SingleActiveTaskTest(DeliveryBaseTest):
    """一个骑手同一时间只能持有一个进行中的配送任务。"""

    def test_courier_cannot_grab_second_order(self) -> None:
        first = self.make_ready_order()
        second = self.make_ready_order()
        self.container.delivery.grab(self.courier, first.order_no)
        with self.assertRaises(ValidationError):
            self.container.delivery.grab(self.courier, second.order_no)
        # 其他骑手不受影响
        self.container.delivery.grab(self.courier2, second.order_no)

    def test_courier_can_grab_next_after_completion(self) -> None:
        first = self.make_ready_order()
        second = self.make_ready_order()
        self.container.delivery.grab(self.courier, first.order_no)
        self.container.delivery.pickup(self.courier, first.order_no)
        self.container.delivery.deliver(self.courier, first.order_no)
        self.container.delivery.grab(self.courier, second.order_no)
        task = self.container.tasks.get_by_order(second.order_no)
        self.assertEqual(task.courier_id, self.courier.user_id)

    def test_merchant_cannot_assign_busy_courier(self) -> None:
        first = self.place_default_order()
        self.container.order.accept_order(self.merchant, first.order_no)
        self.container.order.mark_ready(
            self.merchant,
            first.order_no,
            AllocationMethod.MERCHANT_ASSIGN,
            self.courier.user_id,
        )
        second = self.place_default_order()
        self.container.order.accept_order(self.merchant, second.order_no)
        with self.assertRaises(ValidationError):
            self.container.order.mark_ready(
                self.merchant,
                second.order_no,
                AllocationMethod.MERCHANT_ASSIGN,
                self.courier.user_id,
            )
        # 完成第一单后可以继续接第二单
        self.container.delivery.pickup(self.courier, first.order_no)
        self.container.delivery.deliver(self.courier, first.order_no)
        task = self.container.order.mark_ready(
            self.merchant,
            second.order_no,
            AllocationMethod.MERCHANT_ASSIGN,
            self.courier.user_id,
        )
        self.assertEqual(task.courier_id, self.courier.user_id)


class DeliveryLifecycleTest(DeliveryBaseTest):
    def test_pickup_and_deliver_complete_order(self) -> None:
        order = self.make_ready_order()
        self.container.delivery.grab(self.courier, order.order_no)
        self.container.delivery.pickup(self.courier, order.order_no)
        self.assertEqual(self.order_status(order.order_no), OrderStatus.DELIVERING)
        self.container.delivery.deliver(self.courier, order.order_no)
        self.assertEqual(self.order_status(order.order_no), OrderStatus.COMPLETED)
        task = self.container.tasks.get_by_order(order.order_no)
        self.assertEqual(task.status, DeliveryStatus.COMPLETED)
        self.assertIsNotNone(task.picked_at)
        self.assertIsNotNone(task.delivered_at)
        self.assertEqual(self.container.dishes.get("d1").sales, 101)
        self.assertEqual(self.container.stores.get("s1").sales, 1)

    def test_pickup_requires_owner(self) -> None:
        order = self.make_ready_order()
        self.container.delivery.grab(self.courier, order.order_no)
        with self.assertRaises(PermissionDeniedError):
            self.container.delivery.pickup(self.courier2, order.order_no)
        with self.assertRaises(PermissionDeniedError):
            self.container.delivery.deliver(self.courier2, order.order_no)

    def test_pickup_wrong_state(self) -> None:
        order = self.make_ready_order()
        self.container.delivery.grab(self.courier, order.order_no)
        self.container.delivery.pickup(self.courier, order.order_no)
        with self.assertRaises(ValidationError):
            self.container.delivery.pickup(self.courier, order.order_no)

    def test_deliver_wrong_state(self) -> None:
        order = self.make_ready_order()
        self.container.delivery.grab(self.courier, order.order_no)
        with self.assertRaises(ValidationError):
            self.container.delivery.deliver(self.courier, order.order_no)


class DeliveryFailureTest(DeliveryBaseTest):
    def test_fail_requires_reason(self) -> None:
        order = self.make_delivering_order()
        with self.assertRaises(ValidationError):
            self.container.delivery.fail(
                self.courier, order.order_no, "   ", RefundAction.REDISPATCH
            )

    def test_fail_redispatch_creates_new_task(self) -> None:
        order = self.make_delivering_order()
        self.container.delivery.fail(
            self.courier, order.order_no, "联系不上顾客", RefundAction.REDISPATCH
        )
        self.assertEqual(self.order_status(order.order_no), OrderStatus.PENDING_DELIVERY)
        tasks = self.container.tasks.list_by_order(order.order_no)
        self.assertEqual(len(tasks), 2)
        old_task, new_task = tasks
        self.assertEqual(old_task.status, DeliveryStatus.FAILED)
        self.assertEqual(old_task.failed_reason, "联系不上顾客")
        self.assertEqual(new_task.status, DeliveryStatus.UNASSIGNED)
        self.assertIsNone(new_task.courier_id)
        board = self.container.delivery.board(self.courier2)
        self.assertEqual(len(board), 1)
        self.assertEqual(board[0].task.task_id, new_task.task_id)
        # 新骑手可以重新抢单并完成
        self.container.delivery.grab(self.courier2, order.order_no)
        self.container.delivery.pickup(self.courier2, order.order_no)
        self.container.delivery.deliver(self.courier2, order.order_no)
        self.assertEqual(self.order_status(order.order_no), OrderStatus.COMPLETED)

    def test_fail_cancel_refunds(self) -> None:
        order = self.make_delivering_order()
        self.container.delivery.fail(
            self.courier, order.order_no, "餐品损坏", RefundAction.CANCEL_REFUND
        )
        updated = self.container.orders.get(order.order_no)
        self.assertEqual(updated.status, OrderStatus.CANCELLED)
        self.assertEqual(updated.payment_status, PaymentStatus.REFUNDED)
        self.assertEqual(updated.refund_status, RefundStatus.REFUNDED)
        refund = self.container.payment.get_refund(order.order_no)
        self.assertIsNotNone(refund)
        self.assertEqual(refund.amount.cents, 2500)

    def test_fail_wrong_state(self) -> None:
        order = self.make_ready_order()
        self.container.delivery.grab(self.courier, order.order_no)
        with self.assertRaises(ValidationError):
            self.container.delivery.fail(
                self.courier, order.order_no, "未取餐", RefundAction.REDISPATCH
            )


if __name__ == "__main__":
    unittest.main()
