"""订单状态机测试。"""

from __future__ import annotations

import unittest

from shared.domain.enums import OrderStatus
from shared.domain.exceptions import InvalidTransitionError
from shared.domain.order_state_machine import OrderAction, OrderStateMachine


class OrderStateMachineTest(unittest.TestCase):
    def setUp(self) -> None:
        self.machine = OrderStateMachine()

    def test_main_path(self) -> None:
        path = [
            (OrderStatus.PENDING_ACCEPT, OrderAction.ACCEPT, OrderStatus.PREPARING),
            (OrderStatus.PREPARING, OrderAction.READY, OrderStatus.PENDING_DELIVERY),
            (OrderStatus.PENDING_DELIVERY, OrderAction.GRAB, OrderStatus.PENDING_PICKUP),
            (OrderStatus.PENDING_PICKUP, OrderAction.PICKUP, OrderStatus.DELIVERING),
            (OrderStatus.DELIVERING, OrderAction.DELIVER, OrderStatus.COMPLETED),
        ]
        for current, action, target in path:
            self.assertEqual(self.machine.target_for(current, action), target)
            self.machine.ensure(current, target, action)

    def test_cancel_paths(self) -> None:
        cases = [
            (OrderStatus.PENDING_ACCEPT, OrderAction.REJECT),
            (OrderStatus.PENDING_ACCEPT, OrderAction.CANCEL),
            (OrderStatus.PENDING_ACCEPT, OrderAction.TIMEOUT),
            (OrderStatus.PREPARING, OrderAction.CANCEL),
            (OrderStatus.PENDING_DELIVERY, OrderAction.CANCEL),
            (OrderStatus.PENDING_PICKUP, OrderAction.CANCEL),
            (OrderStatus.DELIVERING, OrderAction.FAIL_CANCEL),
        ]
        for current, action in cases:
            self.assertEqual(
                self.machine.target_for(current, action), OrderStatus.CANCELLED
            )

    def test_delivery_failure_redispatch(self) -> None:
        self.assertEqual(
            self.machine.target_for(
                OrderStatus.DELIVERING, OrderAction.FAIL_REDISPATCH
            ),
            OrderStatus.PENDING_DELIVERY,
        )

    def test_reassign_keeps_pending_delivery(self) -> None:
        self.assertEqual(
            self.machine.target_for(
                OrderStatus.PENDING_DELIVERY, OrderAction.REASSIGN
            ),
            OrderStatus.PENDING_DELIVERY,
        )

    def test_assign_enters_pending_pickup(self) -> None:
        self.assertEqual(
            self.machine.target_for(
                OrderStatus.PENDING_DELIVERY, OrderAction.ASSIGN
            ),
            OrderStatus.PENDING_PICKUP,
        )

    def test_invalid_transition_raises(self) -> None:
        with self.assertRaises(InvalidTransitionError):
            self.machine.ensure(
                OrderStatus.PENDING_ACCEPT,
                OrderStatus.COMPLETED,
                OrderAction.DELIVER,
            )
        with self.assertRaises(InvalidTransitionError):
            self.machine.target_for(OrderStatus.COMPLETED, OrderAction.ACCEPT)

    def test_can_apply_and_allowed_actions(self) -> None:
        self.assertTrue(
            self.machine.can_apply(OrderStatus.PENDING_ACCEPT, OrderAction.ACCEPT)
        )
        self.assertFalse(
            self.machine.can_apply(OrderStatus.PENDING_ACCEPT, OrderAction.DELIVER)
        )
        self.assertIn(
            OrderAction.REJECT,
            self.machine.allowed_actions(OrderStatus.PENDING_ACCEPT),
        )
        self.assertEqual(self.machine.allowed_actions(OrderStatus.COMPLETED), [])

    def test_terminal_states(self) -> None:
        for status in (OrderStatus.COMPLETED, OrderStatus.CANCELLED):
            self.assertTrue(status.is_terminal)
            self.assertFalse(status.is_active)
        self.assertTrue(OrderStatus.PREPARING.is_active)

    def test_transition_map_is_copy(self) -> None:
        mapping = self.machine.transition_map()
        mapping[OrderStatus.PENDING_ACCEPT].clear()
        self.assertIn(
            OrderAction.ACCEPT,
            self.machine.allowed_actions(OrderStatus.PENDING_ACCEPT),
        )


if __name__ == "__main__":
    unittest.main()
