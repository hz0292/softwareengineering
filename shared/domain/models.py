"""领域实体与只读视图对象。

实体只负责保存数据与少量派生属性，所有跨实体规则放在服务层，
这样单元测试可以在不启动界面的情况下验证业务。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from math import asin, cos, radians, sin, sqrt
from typing import Any

from shared.domain.enums import (
    AccountRequestSource,
    AccountRequestStatus,
    AllocationMethod,
    BusinessStatus,
    DeliveryStatus,
    OrderStatus,
    PaymentStatus,
    ProfileChangeStatus,
    ProfileChangeTarget,
    RefundStatus,
    ShelfStatus,
    UserRole,
)
from shared.domain.money import Money


def now() -> datetime:
    """统一的时间入口，便于测试时打桩。"""
    return datetime.now()


@dataclass
class User:
    """系统账号。"""

    user_id: str
    account: str
    name: str
    phone: str
    role: UserRole
    password_hash: str = ""
    created_at: datetime = field(default_factory=now)
    is_active: bool = True

    @property
    def display_name(self) -> str:
        """脱敏后的显示名，例如「张*」。"""
        if len(self.name) <= 1:
            return self.name
        return f"{self.name[0]}{'*' * (len(self.name) - 1)}"

    @property
    def is_customer(self) -> bool:
        return self.role is UserRole.CUSTOMER


@dataclass
class AccountRequest:
    """待审批的账号申请；``password_hash`` 不会通过 JSON 暴露。"""

    request_id: str
    account: str
    name: str
    phone: str
    role: UserRole
    source: AccountRequestSource
    status: AccountRequestStatus
    created_at: datetime = field(default_factory=now)
    requester_id: str | None = None
    requester_name: str = ""
    reviewed_by: str | None = None
    reviewed_by_name: str = ""
    reviewed_at: datetime | None = None
    review_note: str = ""
    password_hash: str = ""


@dataclass
class ProfileChangeRequest:
    """店铺或骑手资料变更申请，管理员通过后才写入正式档案。"""

    request_id: str
    target_type: ProfileChangeTarget
    target_id: str
    target_name: str
    requester_id: str
    requester_name: str
    payload: dict[str, Any]
    status: ProfileChangeStatus
    created_at: datetime = field(default_factory=now)
    before: dict[str, Any] = field(default_factory=dict)
    reviewed_by: str | None = None
    reviewed_by_name: str = ""
    reviewed_at: datetime | None = None
    review_note: str = ""


@dataclass
class Address:
    """顾客收货地址。"""

    address_id: str
    customer_id: str
    contact: str
    phone: str
    detail: str
    region_code: str
    longitude: float = 0.0
    latitude: float = 0.0
    is_default: bool = False

    @property
    def is_complete(self) -> bool:
        """地址完整性校验：联系人、电话、明细、区域均不能为空。"""
        return bool(
            self.contact.strip()
            and self.phone.strip()
            and len(self.phone.strip()) >= 6
            and self.detail.strip()
            and self.region_code.strip()
        )

    @property
    def full_text(self) -> str:
        """用于订单快照的完整地址。"""
        if self.detail.startswith(self.region_code):
            return self.detail
        return f"{self.region_code}{self.detail}"

    @property
    def coordinates(self) -> tuple[float, float]:
        return self.longitude, self.latitude


@dataclass
class Store:
    """店铺档案。"""

    store_id: str
    merchant_id: str
    name: str
    business_hours: str
    contact: str
    status: BusinessStatus
    sales: int
    address: str
    region_code: str
    longitude: float = 0.0
    latitude: float = 0.0
    violation_count: int = 0
    description: str = ""
    area_name: str = ""

    @property
    def is_open(self) -> bool:
        return self.status is BusinessStatus.OPEN

    @property
    def coordinates(self) -> tuple[float, float]:
        return self.longitude, self.latitude


@dataclass
class DeliveryRange:
    """店铺配送范围，按区域编码和最大距离描述。"""

    range_id: str
    store_id: str
    region_code: str
    area_name: str
    max_distance_km: float = 5.0

    def contains(self, address: Address, distance: float) -> bool:
        """区域相同且距离不超过上限时视为在范围内。"""
        return self.region_code == address.region_code and distance <= self.max_distance_km


@dataclass
class Category:
    """菜品分类。"""

    category_id: str
    store_id: str
    name: str
    sort_order: int = 0


@dataclass
class Dish:
    """菜品。``store_name`` 与 ``store_status`` 为查询时联表填充的只读字段。"""

    dish_id: str
    store_id: str
    category_id: str
    name: str
    price: Money
    sold_out: bool
    shelf_status: ShelfStatus
    sales: int
    description: str = ""
    image_url: str = ""
    updated_at: datetime = field(default_factory=now)
    category_name: str = ""
    store_name: str = ""
    store_status: BusinessStatus = BusinessStatus.OPEN

    @property
    def is_on_shelf(self) -> bool:
        return self.shelf_status is ShelfStatus.ON_SHELF

    @property
    def is_available(self) -> bool:
        """是否允许顾客下单。"""
        return (
            self.is_on_shelf
            and not self.sold_out
            and self.store_status is BusinessStatus.OPEN
        )

    @property
    def availability_text(self) -> str:
        if self.shelf_status is ShelfStatus.OFF_SHELF:
            return "已下架"
        if self.sold_out:
            return "售罄"
        if self.store_status is not BusinessStatus.OPEN:
            return self.store_status.value
        return "可售"


@dataclass
class Cart:
    """购物车，一个顾客对一家店铺最多一个。"""

    cart_id: str
    customer_id: str
    store_id: str
    created_at: datetime = field(default_factory=now)


@dataclass
class CartLine:
    """购物车行，聚合菜品信息。"""

    dish: Dish
    quantity: int

    @property
    def subtotal(self) -> Money:
        return self.dish.price * self.quantity


@dataclass
class OrderItem:
    """订单明细快照，菜品改名或改价后仍可复现。"""

    order_no: str
    dish_id: str
    dish_name: str
    category_name: str
    unit_price: Money
    quantity: int
    amount: Money
    remark: str = ""


@dataclass
class Order:
    """订单主实体。"""

    order_no: str
    customer_id: str
    store_id: str
    created_at: datetime
    goods_amount: Money
    delivery_fee: Money
    total_amount: Money
    status: OrderStatus
    payment_status: PaymentStatus
    address_snapshot: str
    contact_snapshot: str
    phone_snapshot: str
    region_code: str
    longitude: float = 0.0
    latitude: float = 0.0
    remark: str = ""
    cancel_reason: str = ""
    completed_at: datetime | None = None
    refund_status: RefundStatus | None = None
    store_name: str = ""
    customer_name: str = ""

    @property
    def is_paid(self) -> bool:
        return self.payment_status is PaymentStatus.PAID

    @property
    def is_refunded(self) -> bool:
        return self.payment_status is PaymentStatus.REFUNDED

    @property
    def refund_text(self) -> str:
        return self.refund_status.value if self.refund_status else "无"


@dataclass
class PaymentRecord:
    """支付记录。"""

    payment_id: str
    order_no: str
    channel: str
    amount: Money
    status: PaymentStatus
    paid_at: datetime | None = None
    transaction_no: str = ""


@dataclass
class DeliveryTask:
    """配送任务。"""

    task_id: str
    order_no: str
    store_id: str
    allocation_method: AllocationMethod
    status: DeliveryStatus
    created_at: datetime
    courier_id: str | None = None
    accepted_at: datetime | None = None
    picked_at: datetime | None = None
    delivered_at: datetime | None = None
    failed_reason: str = ""
    distance_km: float = 0.0
    area_code: str = ""

    @property
    def courier_text(self) -> str:
        return self.courier_id or "待分配"


@dataclass
class RefundRecord:
    """退款记录。"""

    refund_id: str
    order_no: str
    payment_id: str
    amount: Money
    reason: str
    status: RefundStatus
    channel: str
    created_at: datetime
    refunded_at: datetime | None = None


@dataclass
class OrderStatusChange:
    """订单状态变更轨迹，只追加不修改。"""

    record_id: int
    order_no: str
    from_status: OrderStatus
    to_status: OrderStatus
    changed_at: datetime
    operator_id: str
    operator_name: str
    reason: str = ""


@dataclass
class NotificationRecord:
    """通知记录。"""

    notification_id: int
    user_id: str
    notice_type: str
    content: str
    created_at: datetime
    result: str = "已发送"


@dataclass
class OperationLog:
    """操作日志，只追加不修改。"""

    log_id: int
    operator_id: str
    operator_name: str
    operated_at: datetime
    target: str
    action: str
    result: str
    reason: str = ""


@dataclass
class CheckoutQuote:
    """结算试算结果。"""

    store: Store
    address: Address | None
    lines: list[CartLine]
    goods_amount: Money
    delivery_fee: Money
    total_amount: Money
    address_ok: bool
    range_ok: bool
    distance_km: float
    errors: list[str] = field(default_factory=list)

    @property
    def can_submit(self) -> bool:
        return not self.errors

    @property
    def address_text(self) -> str:
        return "通过" if self.address_ok else "不完整"

    @property
    def range_text(self) -> str:
        return "在范围内" if self.range_ok else "超出范围"


@dataclass
class OrderDetail:
    """订单详情聚合。"""

    order: Order
    items: list[OrderItem]
    payment: PaymentRecord | None
    delivery: DeliveryTask | None
    refund: RefundRecord | None
    status_changes: list[OrderStatusChange]
    store: Store | None
    customer: User | None
    courier: User | None


@dataclass
class DeliveryBoardItem:
    """抢单大厅卡片数据。"""

    task: DeliveryTask
    order: Order
    store: Store
    item_count: int
    customer_name: str = ""
    customer_phone: str = ""


@dataclass
class StatsSummary:
    """统计汇总。"""

    date_from: str
    date_to: str
    order_count: int
    sales_amount: Money
    refund_count: int
    valid_order_count: int
    store_rankings: list["StoreRanking"] = field(default_factory=list)
    dish_rankings: list["DishRanking"] = field(default_factory=list)


@dataclass
class StoreRanking:
    """店铺排行。"""

    rank: int
    store_id: str
    store_name: str
    order_count: int
    sales_amount: Money


@dataclass
class DishRanking:
    """菜品销量排行。"""

    rank: int
    dish_name: str
    store_name: str
    quantity: int


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """使用 Haversine 公式计算两点间距离（千米）。"""
    if lat1 == lat2 and lon1 == lon2:
        return 0.0
    earth_radius = 6371.0
    d_lat = radians(lat2 - lat1)
    d_lon = radians(lon2 - lon1)
    a = sin(d_lat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(d_lon / 2) ** 2
    return round(2 * earth_radius * asin(sqrt(a)), 2)


def decimal_to_float(value: Decimal) -> float:
    """辅助函数：把 Decimal 转为 float。"""
    return float(value)
