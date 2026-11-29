"""数据库行到领域对象的映射。

把 SQL 细节集中在数据层，服务层与界面层只看到 dataclass。
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime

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
from shared.domain.models import (
    AccountRequest,
    Address,
    Cart,
    Category,
    DeliveryRange,
    DeliveryTask,
    Dish,
    NotificationRecord,
    OperationLog,
    Order,
    OrderItem,
    OrderStatusChange,
    PaymentRecord,
    ProfileChangeRequest,
    RefundRecord,
    Store,
    User,
)
from shared.domain.money import Money


def parse_datetime(value: str | None) -> datetime | None:
    """解析 ISO 时间文本。"""
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def datetime_text(value: datetime | None) -> str | None:
    """把时间转换为 ISO 文本。"""
    return value.isoformat(timespec="seconds") if value else None


def _has(row: sqlite3.Row, key: str) -> bool:
    return key in row.keys()


def row_to_user(row: sqlite3.Row) -> User:
    keys = row.keys()
    return User(
        user_id=row["user_id"],
        account=row["account"],
        name=row["name"],
        phone=row["phone"],
        role=UserRole.from_value(row["role"]),
        password_hash=row["password_hash"],
        created_at=parse_datetime(row["created_at"]) or datetime.now(),
        is_active=bool(row["is_active"]) if "is_active" in keys else True,
    )


def row_to_address(row: sqlite3.Row) -> Address:
    return Address(
        address_id=row["address_id"],
        customer_id=row["customer_id"],
        contact=row["contact"],
        phone=row["phone"],
        detail=row["detail"],
        region_code=row["region_code"],
        longitude=row["longitude"],
        latitude=row["latitude"],
        is_default=bool(row["is_default"]),
    )


def row_to_store(row: sqlite3.Row) -> Store:
    return Store(
        store_id=row["store_id"],
        merchant_id=row["merchant_id"],
        name=row["name"],
        business_hours=row["business_hours"],
        contact=row["contact"],
        status=BusinessStatus.from_value(row["status"]),
        sales=row["sales"],
        address=row["address"],
        region_code=row["region_code"],
        longitude=row["longitude"],
        latitude=row["latitude"],
        violation_count=row["violation_count"],
        description=row["description"],
        area_name=row["area_name"],
    )


def row_to_delivery_range(row: sqlite3.Row) -> DeliveryRange:
    return DeliveryRange(
        range_id=row["range_id"],
        store_id=row["store_id"],
        region_code=row["region_code"],
        area_name=row["area_name"],
        max_distance_km=row["max_distance_km"],
    )


def row_to_category(row: sqlite3.Row) -> Category:
    return Category(
        category_id=row["category_id"],
        store_id=row["store_id"],
        name=row["name"],
        sort_order=row["sort_order"],
    )


def row_to_cart(row: sqlite3.Row) -> Cart:
    return Cart(
        cart_id=row["cart_id"],
        customer_id=row["customer_id"],
        store_id=row["store_id"],
        created_at=parse_datetime(row["created_at"]) or datetime.now(),
    )


def row_to_dish(row: sqlite3.Row) -> Dish:
    keys = row.keys()
    return Dish(
        dish_id=row["dish_id"],
        store_id=row["store_id"],
        category_id=row["category_id"],
        name=row["name"],
        price=Money.from_cents(row["price_cents"]),
        sold_out=bool(row["sold_out"]),
        shelf_status=ShelfStatus.from_value(row["shelf_status"]),
        sales=row["sales"],
        description=row["description"],
        image_url=row["image_url"] if "image_url" in keys else "",
        updated_at=parse_datetime(row["updated_at"]) or datetime.now(),
        category_name=row["category_name"] if "category_name" in keys else "",
        store_name=row["store_name"] if "store_name" in keys else "",
        store_status=(
            BusinessStatus.from_value(row["store_status"])
            if "store_status" in keys
            else BusinessStatus.OPEN
        ),
    )


def row_to_order(row: sqlite3.Row) -> Order:
    keys = row.keys()
    refund_status = row["refund_status"] if "refund_status" in keys else None
    return Order(
        order_no=row["order_no"],
        customer_id=row["customer_id"],
        store_id=row["store_id"],
        created_at=parse_datetime(row["created_at"]) or datetime.now(),
        goods_amount=Money.from_cents(row["goods_cents"]),
        delivery_fee=Money.from_cents(row["delivery_fee_cents"]),
        total_amount=Money.from_cents(row["total_cents"]),
        status=OrderStatus.from_value(row["status"]),
        payment_status=PaymentStatus.from_value(row["payment_status"]),
        refund_status=RefundStatus.from_value(refund_status) if refund_status else None,
        address_snapshot=row["address_snapshot"],
        contact_snapshot=row["contact_snapshot"],
        phone_snapshot=row["phone_snapshot"],
        region_code=row["region_code"],
        longitude=row["longitude"],
        latitude=row["latitude"],
        remark=row["remark"],
        cancel_reason=row["cancel_reason"],
        completed_at=parse_datetime(row["completed_at"]),
        store_name=row["store_name"] if "store_name" in keys else "",
        customer_name=row["customer_name"] if "customer_name" in keys else "",
    )


def row_to_order_item(row: sqlite3.Row) -> OrderItem:
    return OrderItem(
        order_no=row["order_no"],
        dish_id=row["dish_id"],
        dish_name=row["dish_name"],
        category_name=row["category_name"],
        unit_price=Money.from_cents(row["unit_price_cents"]),
        quantity=row["quantity"],
        amount=Money.from_cents(row["amount_cents"]),
        remark=row["remark"],
    )


def row_to_payment(row: sqlite3.Row) -> PaymentRecord:
    return PaymentRecord(
        payment_id=row["payment_id"],
        order_no=row["order_no"],
        channel=row["channel"],
        amount=Money.from_cents(row["amount_cents"]),
        status=PaymentStatus.from_value(row["status"]),
        paid_at=parse_datetime(row["paid_at"]),
        transaction_no=row["transaction_no"],
    )


def row_to_delivery_task(row: sqlite3.Row) -> DeliveryTask:
    return DeliveryTask(
        task_id=row["task_id"],
        order_no=row["order_no"],
        store_id=row["store_id"],
        courier_id=row["courier_id"],
        allocation_method=AllocationMethod.from_value(row["allocation_method"]),
        status=DeliveryStatus.from_value(row["status"]),
        created_at=parse_datetime(row["created_at"]) or datetime.now(),
        accepted_at=parse_datetime(row["accepted_at"]),
        picked_at=parse_datetime(row["picked_at"]),
        delivered_at=parse_datetime(row["delivered_at"]),
        failed_reason=row["failed_reason"],
        distance_km=row["distance_km"],
        area_code=row["area_code"],
    )


def row_to_refund(row: sqlite3.Row) -> RefundRecord:
    return RefundRecord(
        refund_id=row["refund_id"],
        order_no=row["order_no"],
        payment_id=row["payment_id"],
        amount=Money.from_cents(row["amount_cents"]),
        reason=row["reason"],
        status=RefundStatus.from_value(row["status"]),
        channel=row["channel"],
        created_at=parse_datetime(row["created_at"]) or datetime.now(),
        refunded_at=parse_datetime(row["refunded_at"]),
    )


def row_to_status_change(row: sqlite3.Row) -> OrderStatusChange:
    return OrderStatusChange(
        record_id=row["record_id"],
        order_no=row["order_no"],
        from_status=OrderStatus.from_value(row["from_status"]),
        to_status=OrderStatus.from_value(row["to_status"]),
        changed_at=parse_datetime(row["changed_at"]) or datetime.now(),
        operator_id=row["operator_id"],
        operator_name=row["operator_name"],
        reason=row["reason"],
    )


def row_to_notification(row: sqlite3.Row) -> NotificationRecord:
    return NotificationRecord(
        notification_id=row["notification_id"],
        user_id=row["user_id"],
        notice_type=row["notice_type"],
        content=row["content"],
        created_at=parse_datetime(row["created_at"]) or datetime.now(),
        result=row["result"],
    )


def row_to_log(row: sqlite3.Row) -> OperationLog:
    return OperationLog(
        log_id=row["log_id"],
        operator_id=row["operator_id"],
        operator_name=row["operator_name"],
        operated_at=parse_datetime(row["operated_at"]) or datetime.now(),
        target=row["target"],
        action=row["action"],
        result=row["result"],
        reason=row["reason"],
    )


def row_to_account_request(row: sqlite3.Row) -> AccountRequest:
    return AccountRequest(
        request_id=row["request_id"],
        account=row["account"],
        name=row["name"],
        phone=row["phone"],
        role=UserRole.from_value(row["role"]),
        source=AccountRequestSource.from_value(row["source"]),
        status=AccountRequestStatus.from_value(row["status"]),
        created_at=parse_datetime(row["created_at"]) or datetime.now(),
        requester_id=row["requester_id"],
        requester_name=row["requester_name"],
        reviewed_by=row["reviewed_by"],
        reviewed_by_name=row["reviewed_by_name"],
        reviewed_at=parse_datetime(row["reviewed_at"]),
        review_note=row["review_note"],
        password_hash=row["password_hash"],
    )


def _json_object(value: str | None) -> dict[str, object]:
    """把数据库里的 JSON 文本还原为字典。"""
    if not value:
        return {}
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def row_to_profile_change(row: sqlite3.Row) -> ProfileChangeRequest:
    return ProfileChangeRequest(
        request_id=row["request_id"],
        target_type=ProfileChangeTarget.from_value(row["target_type"]),
        target_id=row["target_id"],
        target_name=row["target_name"],
        requester_id=row["requester_id"],
        requester_name=row["requester_name"],
        payload=_json_object(row["payload"]),
        status=ProfileChangeStatus.from_value(row["status"]),
        created_at=parse_datetime(row["created_at"]) or datetime.now(),
        before=_json_object(row["before_snapshot"]),
        reviewed_by=row["reviewed_by"],
        reviewed_by_name=row["reviewed_by_name"],
        reviewed_at=parse_datetime(row["reviewed_at"]),
        review_note=row["review_note"],
    )
