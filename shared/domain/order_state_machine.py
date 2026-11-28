"""订单状态机。

设计要点（与实验二状态机图保持一致）：

1. 状态只能由业务动作推进，禁止直接赋值；
2. 所有异常出口统一收敛到「已取消」，取消时由订单服务触发退款；
3. 「配送中 → 待配送」是配送失败后的重派分支；
4. 「待配送 → 待配送」表示重新指派，只记录轨迹，不改变主状态。

状态机本身不访问数据库，因此可以独立做穷举测试。
"""

from __future__ import annotations

from enum import Enum

from shared.domain.enums import OrderStatus
from shared.domain.exceptions import InvalidTransitionError


class OrderAction(str, Enum):
    """能够触发订单状态变化的业务动作。"""

    ACCEPT = "接单"
    REJECT = "拒单"
    READY = "标记制作完成"
    GRAB = "抢单"
    ASSIGN = "确认指派"
    REASSIGN = "重新指派"
    PICKUP = "取餐"
    DELIVER = "送达"
    FAIL_REDISPATCH = "配送失败-重新派单"
    FAIL_CANCEL = "配送失败-取消退款"
    CANCEL = "取消订单"
    TIMEOUT = "超时未接单"


_TRANSITIONS: dict[OrderStatus, dict[OrderAction, OrderStatus]] = {
    OrderStatus.PENDING_ACCEPT: {
        OrderAction.ACCEPT: OrderStatus.PREPARING,
        OrderAction.REJECT: OrderStatus.CANCELLED,
        OrderAction.CANCEL: OrderStatus.CANCELLED,
        OrderAction.TIMEOUT: OrderStatus.CANCELLED,
    },
    OrderStatus.PREPARING: {
        OrderAction.READY: OrderStatus.PENDING_DELIVERY,
        OrderAction.CANCEL: OrderStatus.CANCELLED,
    },
    OrderStatus.PENDING_DELIVERY: {
        OrderAction.GRAB: OrderStatus.PENDING_PICKUP,
        OrderAction.ASSIGN: OrderStatus.PENDING_PICKUP,
        OrderAction.REASSIGN: OrderStatus.PENDING_DELIVERY,
        OrderAction.CANCEL: OrderStatus.CANCELLED,
    },
    OrderStatus.PENDING_PICKUP: {
        OrderAction.PICKUP: OrderStatus.DELIVERING,
        OrderAction.CANCEL: OrderStatus.CANCELLED,
    },
    OrderStatus.DELIVERING: {
        OrderAction.DELIVER: OrderStatus.COMPLETED,
        OrderAction.FAIL_REDISPATCH: OrderStatus.PENDING_DELIVERY,
        OrderAction.FAIL_CANCEL: OrderStatus.CANCELLED,
    },
    OrderStatus.COMPLETED: {},
    OrderStatus.CANCELLED: {},
}


class OrderStateMachine:
    """无状态的订单状态机。"""

    @staticmethod
    def target_for(current: OrderStatus, action: OrderAction) -> OrderStatus:
        """返回动作执行后的目标状态。"""
        target = _TRANSITIONS.get(current, {}).get(action)
        if target is None:
            raise InvalidTransitionError(current.value, "未知", action.value)
        return target

    @staticmethod
    def can_apply(current: OrderStatus, action: OrderAction) -> bool:
        """判断当前状态是否允许执行动作。"""
        return action in _TRANSITIONS.get(current, {})

    @staticmethod
    def ensure(current: OrderStatus, target: OrderStatus, action: OrderAction) -> None:
        """确认迁移合法，否则抛出 ``InvalidTransitionError``。"""
        expected = _TRANSITIONS.get(current, {}).get(action)
        if expected is None or expected is not target:
            raise InvalidTransitionError(current.value, target.value, action.value)

    @staticmethod
    def allowed_actions(current: OrderStatus) -> list[OrderAction]:
        """列出当前状态允许的动作，供界面动态禁用按钮。"""
        return list(_TRANSITIONS.get(current, {}).keys())

    @staticmethod
    def transition_map() -> dict[OrderStatus, dict[OrderAction, OrderStatus]]:
        """返回状态迁移表副本，供文档与测试使用。"""
        return {status: dict(actions) for status, actions in _TRANSITIONS.items()}
