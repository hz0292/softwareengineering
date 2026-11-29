"""系统使用的业务枚举。

枚举值直接使用中文文案，既方便写入 SQLite，也方便界面展示。
所有枚举都继承 ``str``，因此可以安全地作为字典键或直接与数据库文本比较。
"""

from __future__ import annotations

from enum import Enum


class UserRole(str, Enum):
    """登录角色。"""

    CUSTOMER = "顾客"
    MERCHANT = "商家"
    COURIER = "配送人员"
    ADMIN = "平台管理员"

    @classmethod
    def from_value(cls, value: str) -> "UserRole":
        """把数据库中的文本转换为枚举。"""
        for item in cls:
            if item.value == value:
                return item
        raise ValueError(f"未知用户角色：{value}")

    @property
    def home_title(self) -> str:
        """返回角色对应的首页标题。"""
        return {
            UserRole.CUSTOMER: "顾客端",
            UserRole.MERCHANT: "商家端",
            UserRole.COURIER: "配送端",
            UserRole.ADMIN: "平台管理后台",
        }[self]


class BusinessStatus(str, Enum):
    """店铺营业状态。"""

    OPEN = "营业中"
    SUSPENDED = "暂停营业"
    CLOSED = "已关店"

    @classmethod
    def from_value(cls, value: str) -> "BusinessStatus":
        for item in cls:
            if item.value == value:
                return item
        raise ValueError(f"未知营业状态：{value}")


class ShelfStatus(str, Enum):
    """菜品上架状态。"""

    ON_SHELF = "已上架"
    OFF_SHELF = "已下架"

    @classmethod
    def from_value(cls, value: str) -> "ShelfStatus":
        for item in cls:
            if item.value == value:
                return item
        raise ValueError(f"未知上架状态：{value}")


class OrderStatus(str, Enum):
    """订单主状态。"""

    PENDING_ACCEPT = "待接单"
    PREPARING = "制作中"
    PENDING_DELIVERY = "待配送"
    PENDING_PICKUP = "待取餐"
    DELIVERING = "配送中"
    COMPLETED = "已完成"
    CANCELLED = "已取消"

    @classmethod
    def from_value(cls, value: str) -> "OrderStatus":
        for item in cls:
            if item.value == value:
                return item
        raise ValueError(f"未知订单状态：{value}")

    @property
    def is_terminal(self) -> bool:
        """是否已经结束。"""
        return self in (OrderStatus.COMPLETED, OrderStatus.CANCELLED)

    @property
    def is_active(self) -> bool:
        """是否仍在履约链路中。"""
        return not self.is_terminal


class PaymentStatus(str, Enum):
    """支付状态。"""

    UNPAID = "待支付"
    PAID = "已支付"
    FAILED = "支付失败"
    REFUNDED = "已退款"

    @classmethod
    def from_value(cls, value: str) -> "PaymentStatus":
        for item in cls:
            if item.value == value:
                return item
        raise ValueError(f"未知支付状态：{value}")


class DeliveryStatus(str, Enum):
    """配送任务状态。"""

    UNASSIGNED = "待分配"
    PENDING_ACCEPT = "待接单"
    PENDING_PICKUP = "待取餐"
    DELIVERING = "配送中"
    COMPLETED = "已完成"
    FAILED = "配送失败"

    @classmethod
    def from_value(cls, value: str) -> "DeliveryStatus":
        for item in cls:
            if item.value == value:
                return item
        raise ValueError(f"未知配送状态：{value}")


class AllocationMethod(str, Enum):
    """配送任务分配方式。"""

    MERCHANT_ASSIGN = "商家指派"
    PLATFORM_DISPATCH = "平台派单"
    GRAB = "抢单"

    @classmethod
    def from_value(cls, value: str) -> "AllocationMethod":
        for item in cls:
            if item.value == value:
                return item
        raise ValueError(f"未知分配方式：{value}")


class RefundStatus(str, Enum):
    """退款状态。"""

    PENDING = "待退款"
    PROCESSING = "退款中"
    REFUNDED = "已退款"
    FAILED = "退款失败"

    @classmethod
    def from_value(cls, value: str) -> "RefundStatus":
        for item in cls:
            if item.value == value:
                return item
        raise ValueError(f"未知退款状态：{value}")


class RefundAction(str, Enum):
    """配送失败后的处理分支。"""

    REDISPATCH = "重新派单"
    CANCEL_REFUND = "取消并退款"

    @classmethod
    def from_value(cls, value: str) -> "RefundAction":
        for item in cls:
            if item.value == value:
                return item
        raise ValueError(f"未知配送失败处理方式：{value}")


class SupervisionAction(str, Enum):
    """平台对店铺的处置动作。"""

    SUSPEND = "暂停营业"
    CLOSE = "关闭店铺"
    RESUME = "恢复营业"


class DishSupervisionAction(str, Enum):
    """平台对菜品的处置动作。"""

    OFF_SHELF = "下架菜品"
    ON_SHELF = "恢复上架"


class AccountRequestStatus(str, Enum):
    """账号申请状态。"""

    PENDING = "待审批"
    APPROVED = "已通过"
    REJECTED = "已拒绝"

    @classmethod
    def from_value(cls, value: str) -> "AccountRequestStatus":
        for item in cls:
            if item.value == value:
                return item
        raise ValueError(f"未知账号申请状态：{value}")


class AccountRequestSource(str, Enum):
    """账号申请来源。"""

    PUBLIC = "公开申请"
    ADMIN = "管理员创建"

    @classmethod
    def from_value(cls, value: str) -> "AccountRequestSource":
        for item in cls:
            if item.value == value:
                return item
        raise ValueError(f"未知账号申请来源：{value}")


class ProfileChangeTarget(str, Enum):
    """资料变更的审核对象。"""

    STORE = "店铺"
    COURIER = "骑手"

    @classmethod
    def from_value(cls, value: str) -> "ProfileChangeTarget":
        for item in cls:
            if item.value == value:
                return item
        raise ValueError(f"未知资料变更对象：{value}")


class ProfileChangeStatus(str, Enum):
    """资料变更申请状态。"""

    PENDING = "待审核"
    APPROVED = "已通过"
    REJECTED = "已驳回"

    @classmethod
    def from_value(cls, value: str) -> "ProfileChangeStatus":
        for item in cls:
            if item.value == value:
                return item
        raise ValueError(f"未知资料变更状态：{value}")
