"""演示数据。

首次启动时写入四类账号、五家店铺、二十道菜品以及若干历史订单，
让每个角色登录后都能立即看到可操作的数据。

所有演示账号密码均为 ``123456``。
"""

from __future__ import annotations

from datetime import datetime, timedelta

from backend.data.database import Database
from backend.data.mappers import datetime_text
from shared.domain.enums import (
    AllocationMethod,
    BusinessStatus,
    DeliveryStatus,
    OrderStatus,
    PaymentStatus,
    RefundStatus,
    ShelfStatus,
    UserRole,
)
from shared.domain.models import now
from shared.domain.security import hash_password

DEMO_PASSWORD = "123456"

_USERS = [
    ("u_cust1", "customer1", "张伟", "13800000001", UserRole.CUSTOMER),
    ("u_cust2", "customer2", "李娜", "13900000002", UserRole.CUSTOMER),
    ("u_mer1", "merchant1", "王强", "13700000011", UserRole.MERCHANT),
    ("u_mer2", "merchant2", "刘敏", "13700000012", UserRole.MERCHANT),
    ("u_mer3", "merchant3", "陈晨", "13700000013", UserRole.MERCHANT),
    ("u_mer4", "merchant4", "周甜", "13700000014", UserRole.MERCHANT),
    ("u_cour1", "courier1", "李明", "13600000021", UserRole.COURIER),
    ("u_cour2", "courier2", "王芳", "13600000022", UserRole.COURIER),
    ("u_admin", "admin", "赵敏", "13500000031", UserRole.ADMIN),
]

_ADDRESSES = [
    ("addr_1", "u_cust1", "张伟", "13800000001", "朝阳区建国路88号 3单元1202", "朝阳区", 39.9088, 116.3975, 1),
    ("addr_2", "u_cust1", "张伟", "13800000001", "朝阳区建国路92号 1单元1101", "朝阳区", 39.9095, 116.4000, 0),
    ("addr_3", "u_cust2", "李娜", "13900000002", "朝阳区双井6号 2单元603", "朝阳区", 39.8930, 116.4610, 1),
    ("addr_4", "u_cust2", "李娜", "13900000002", "海淀区中关村大街1号 8单元502", "海淀区", 39.9830, 116.3160, 0),
]

_STORES = [
    (
        "s1", "u_mer1", "川味小馆（建国路店）", "10:00-22:00", "010-88880001",
        BusinessStatus.OPEN, 486, "朝阳区建国路88号 1层", "朝阳区", 39.9080,
        116.3970, 0, "川味家常菜，招牌香辣牛肉面。",
    ),
    (
        "s2", "u_mer2", "一面之缘", "09:00-21:00", "010-88880002",
        BusinessStatus.OPEN, 372, "朝阳区建国路92号", "朝阳区", 39.9095,
        116.4000, 0, "手工面食与卤味。",
    ),
    (
        "s3", "u_mer3", "拾光咖啡", "08:00-20:00", "010-88880003",
        BusinessStatus.OPEN, 241, "朝阳区建国路90号", "朝阳区", 39.9075,
        116.3985, 0, "咖啡、果汁与甜点。",
    ),
    (
        "s4", "u_mer4", "甜心烘焙", "09:00-19:00", "010-88880004",
        BusinessStatus.SUSPENDED, 142, "朝阳区大望路26号", "朝阳区", 39.9130,
        116.4700, 1, "当日现烤甜点。",
    ),
    (
        "s5", "u_mer1", "川味小馆（大望路店）", "10:00-22:00", "010-88880005",
        BusinessStatus.OPEN, 98, "朝阳区大望路18号", "朝阳区", 39.9140,
        116.4680, 0, "川味小馆分店。",
    ),
]

_RANGES = [
    ("range_1", "s1", "朝阳区", "建国路片区", 5.0),
    ("range_2", "s2", "朝阳区", "建国路片区", 5.0),
    ("range_3", "s3", "朝阳区", "建国路片区", 5.0),
    ("range_4", "s4", "朝阳区", "大望路片区", 4.0),
    ("range_5", "s5", "朝阳区", "大望路片区", 5.0),
]

_CATEGORIES = [
    ("cat_s1_main", "s1", "主食", 1),
    ("cat_s1_snack", "s1", "小吃", 2),
    ("cat_s1_drink", "s1", "饮品", 3),
    ("cat_s2_main", "s2", "主食", 1),
    ("cat_s2_snack", "s2", "小吃", 2),
    ("cat_s3_drink", "s3", "饮品", 1),
    ("cat_s3_dessert", "s3", "甜点", 2),
    ("cat_s4_dessert", "s4", "甜点", 1),
    ("cat_s4_drink", "s4", "饮品", 2),
    ("cat_s5_main", "s5", "主食", 1),
    ("cat_s5_snack", "s5", "小吃", 2),
]

# (dish_id, store_id, category_id, name, price_cents, stock, sold_out, shelf, sales, description)
_DISHES = [
    ("d1", "s1", "cat_s1_main", "香辣牛肉面", 2200, 20, 0, ShelfStatus.ON_SHELF, 1280, "秘制红汤，微辣，牛肉软烂。"),
    ("d2", "s1", "cat_s1_main", "酸辣粉", 1600, 30, 0, ShelfStatus.ON_SHELF, 540, "红薯粉配酸辣汤底。"),
    ("d3", "s1", "cat_s1_main", "水煮牛肉", 3800, 6, 0, ShelfStatus.ON_SHELF, 310, "麻辣鲜香，分量足。"),
    ("d4", "s1", "cat_s1_snack", "炸鸡套餐", 3200, 15, 0, ShelfStatus.ON_SHELF, 780, "炸鸡配薯条与饮料。"),
    ("d5", "s1", "cat_s1_snack", "冰粉", 1000, 25, 0, ShelfStatus.ON_SHELF, 380, "红糖冰粉，解辣。"),
    ("d6", "s1", "cat_s1_drink", "冰美式咖啡", 1500, 0, 1, ShelfStatus.ON_SHELF, 960, "今日已售罄。"),
    ("d7", "s2", "cat_s2_main", "黄焖鸡米饭", 2300, 8, 0, ShelfStatus.ON_SHELF, 1120, "鸡腿肉配香菇，微辣。"),
    ("d8", "s2", "cat_s2_main", "番茄鸡蛋面", 1800, 25, 0, ShelfStatus.ON_SHELF, 420, "家常番茄鸡蛋面。"),
    ("d9", "s2", "cat_s2_snack", "卤味拼盘", 2800, 12, 0, ShelfStatus.ON_SHELF, 210, "卤蛋、豆干与鸡翅。"),
    ("d10", "s3", "cat_s3_drink", "冰美式咖啡", 1500, 0, 1, ShelfStatus.ON_SHELF, 960, "今日已售罄。"),
    ("d11", "s3", "cat_s3_drink", "鲜榨橙汁", 1200, 40, 0, ShelfStatus.ON_SHELF, 650, "现榨橙汁，无添加。"),
    ("d12", "s3", "cat_s3_dessert", "芒果班戟", 1800, 0, 1, ShelfStatus.OFF_SHELF, 420, "已下架。"),
    ("d13", "s3", "cat_s3_drink", "拿铁咖啡", 1900, 18, 0, ShelfStatus.ON_SHELF, 520, "双份浓缩与牛奶。"),
    ("d14", "s4", "cat_s4_dessert", "提拉米苏", 2600, 10, 0, ShelfStatus.ON_SHELF, 180, "经典意式甜点。"),
    ("d15", "s4", "cat_s4_drink", "珍珠奶茶", 1400, 30, 0, ShelfStatus.ON_SHELF, 260, "黑糖珍珠。"),
    ("d16", "s4", "cat_s4_dessert", "草莓蛋糕", 2400, 5, 0, ShelfStatus.ON_SHELF, 95, "当季草莓。"),
    ("d17", "s5", "cat_s5_main", "香辣牛肉面", 2200, 15, 0, ShelfStatus.ON_SHELF, 210, "分店同款。"),
    ("d18", "s5", "cat_s5_main", "酸辣粉", 1600, 20, 0, ShelfStatus.ON_SHELF, 150, "分店同款。"),
    ("d19", "s5", "cat_s5_snack", "炸鸡套餐", 3200, 9, 0, ShelfStatus.ON_SHELF, 88, "分店同款。"),
    ("d20", "s5", "cat_s5_main", "水煮牛肉", 3800, 4, 0, ShelfStatus.ON_SHELF, 55, "分店同款。"),
]

_DISH_BY_ID = {item[0]: item for item in _DISHES}
_STORE_BY_ID = {item[0]: item for item in _STORES}

# (order_no_suffix, customer, store, items[(dish_id, qty)], minutes_ago, status,
#  delivery_status, courier, refunded, remark)
_HISTORY = [
    ("01", "u_cust1", "s1", [("d1", 1), ("d2", 1)], 6 * 24 * 60, OrderStatus.COMPLETED, DeliveryStatus.COMPLETED, "u_cour1", False, "少辣"),
    ("02", "u_cust1", "s2", [("d7", 1)], 5 * 24 * 60, OrderStatus.CANCELLED, None, None, True, "商家拒单"),
    ("03", "u_cust2", "s3", [("d11", 2)], 4 * 24 * 60, OrderStatus.COMPLETED, DeliveryStatus.COMPLETED, "u_cour2", False, ""),
    ("04", "u_cust1", "s1", [("d3", 1)], 120, OrderStatus.PENDING_ACCEPT, None, None, False, ""),
    ("05", "u_cust2", "s1", [("d4", 1), ("d5", 1)], 60, OrderStatus.PREPARING, None, None, False, "不要香菜"),
    ("06", "u_cust1", "s1", [("d2", 1)], 45, OrderStatus.PENDING_DELIVERY, DeliveryStatus.UNASSIGNED, None, False, ""),
    ("07", "u_cust1", "s2", [("d7", 1)], 30, OrderStatus.PENDING_PICKUP, DeliveryStatus.PENDING_PICKUP, "u_cour1", False, ""),
    ("08", "u_cust2", "s3", [("d13", 2)], 20, OrderStatus.DELIVERING, DeliveryStatus.DELIVERING, "u_cour1", False, "放前台"),
    ("09", "u_cust1", "s3", [("d13", 1)], 8 * 24 * 60, OrderStatus.COMPLETED, DeliveryStatus.COMPLETED, "u_cour2", False, ""),
    ("10", "u_cust2", "s1", [("d1", 2)], 9 * 24 * 60, OrderStatus.COMPLETED, DeliveryStatus.COMPLETED, "u_cour1", False, ""),
    ("11", "u_cust2", "s4", [("d14", 1)], 10 * 24 * 60, OrderStatus.CANCELLED, None, None, True, "店铺暂停营业"),
    ("12", "u_cust1", "s2", [("d8", 1)], 3 * 24 * 60, OrderStatus.COMPLETED, DeliveryStatus.COMPLETED, "u_cour1", False, ""),
    ("13", "u_cust1", "s5", [("d19", 1)], 2 * 24 * 60, OrderStatus.COMPLETED, DeliveryStatus.COMPLETED, "u_cour2", False, ""),
    ("14", "u_cust2", "s2", [("d9", 1)], 10, OrderStatus.PENDING_ACCEPT, None, None, False, ""),
    ("15", "u_cust2", "s3", [("d11", 1)], 25, OrderStatus.PENDING_DELIVERY, DeliveryStatus.UNASSIGNED, None, False, ""),
    ("16", "u_cust1", "s1", [("d1", 1)], 15, OrderStatus.DELIVERING, DeliveryStatus.DELIVERING, "u_cour2", False, "多放醋"),
]

_DELIVERY_FEE = 300


def _clear(db: Database) -> None:
    for table in (
        "operation_logs",
        "notifications",
        "order_status_changes",
        "refunds",
        "delivery_tasks",
        "payments",
        "order_items",
        "orders",
        "cart_items",
        "carts",
        "dishes",
        "categories",
        "delivery_ranges",
        "stores",
        "addresses",
        "users",
    ):
        db.execute(f"DELETE FROM {table}")


def seed_demo_data(db: Database, *, force: bool = False) -> None:
    """写入演示数据；已有数据时默认跳过。"""
    existing = db.scalar("SELECT COUNT(*) FROM users")
    if existing and not force:
        return
    if force:
        _clear(db)
    with db.transaction():
        _seed_users(db)
        _seed_addresses(db)
        _seed_stores(db)
        _seed_categories(db)
        _seed_dishes(db)
        _seed_orders(db)
        _seed_logs(db)


def _seed_users(db: Database) -> None:
    created = datetime_text(now())
    for user_id, account, name, phone, role in _USERS:
        db.execute(
            """
            INSERT INTO users(user_id, account, name, phone, role, password_hash, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, account, name, phone, role.value, hash_password(DEMO_PASSWORD), created),
        )


def _seed_addresses(db: Database) -> None:
    for row in _ADDRESSES:
        db.execute(
            """
            INSERT INTO addresses(address_id, customer_id, contact, phone, detail,
                                  region_code, longitude, latitude, is_default)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            row,
        )


def _seed_stores(db: Database) -> None:
    for row in _STORES:
        db.execute(
            """
            INSERT INTO stores(store_id, merchant_id, name, business_hours, contact,
                               status, sales, address, region_code, longitude,
                               latitude, violation_count, description)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                row[0],
                row[1],
                row[2],
                row[3],
                row[4],
                row[5].value,
                row[6],
                row[7],
                row[8],
                row[9],
                row[10],
                row[11],
                row[12],
            ),
        )
    for row in _RANGES:
        db.execute(
            """
            INSERT INTO delivery_ranges(range_id, store_id, region_code, area_name, max_distance_km)
            VALUES (?, ?, ?, ?, ?)
            """,
            row,
        )


def _seed_categories(db: Database) -> None:
    for row in _CATEGORIES:
        db.execute(
            "INSERT INTO categories(category_id, store_id, name, sort_order) VALUES (?, ?, ?, ?)",
            row,
        )


def _seed_dishes(db: Database) -> None:
    updated = datetime_text(now())
    for row in _DISHES:
        db.execute(
            """
            INSERT INTO dishes(dish_id, store_id, category_id, name, price_cents,
                               stock, sold_out, shelf_status, sales, description, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                row[0],
                row[1],
                row[2],
                row[3],
                row[4],
                row[5],
                row[6],
                row[7].value,
                row[8],
                row[9],
                updated,
            ),
        )


def _seed_orders(db: Database) -> None:
    base = now()
    for suffix, customer_id, store_id, items, minutes_ago, status, delivery_status, courier, refunded, remark in _HISTORY:
        created = base - timedelta(minutes=minutes_ago)
        order_no = f"SO{created:%Y%m%d}{suffix}"
        store = _STORE_BY_ID[store_id]
        address = next(item for item in _ADDRESSES if item[1] == customer_id)
        goods_cents = sum(_DISH_BY_ID[dish_id][4] * qty for dish_id, qty in items)
        total_cents = goods_cents + _DELIVERY_FEE
        payment_status = PaymentStatus.REFUNDED if refunded else PaymentStatus.PAID
        completed_at = created + timedelta(minutes=45) if status is OrderStatus.COMPLETED else None
        cancel_reason = remark if status is OrderStatus.CANCELLED else ""
        refund_status = RefundStatus.REFUNDED if refunded else None
        db.execute(
            """
            INSERT INTO orders(order_no, customer_id, store_id, created_at,
                               goods_cents, delivery_fee_cents, total_cents,
                               status, payment_status, refund_status,
                               address_snapshot, contact_snapshot, phone_snapshot,
                               region_code, longitude, latitude, remark,
                               cancel_reason, completed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                order_no,
                customer_id,
                store_id,
                datetime_text(created),
                goods_cents,
                _DELIVERY_FEE,
                total_cents,
                status.value,
                payment_status.value,
                refund_status.value if refund_status else None,
                address[4],
                address[2],
                address[3],
                address[5],
                address[6],
                address[7],
                "" if status is OrderStatus.CANCELLED else remark,
                cancel_reason,
                datetime_text(completed_at),
            ),
        )
        for dish_id, qty in items:
            dish = _DISH_BY_ID[dish_id]
            db.execute(
                """
                INSERT INTO order_items(order_no, dish_id, dish_name, category_name,
                                        unit_price_cents, quantity, amount_cents, remark)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    order_no,
                    dish_id,
                    dish[3],
                    next(cat[2] for cat in _CATEGORIES if cat[0] == dish[2]),
                    dish[4],
                    qty,
                    dish[4] * qty,
                    remark if status is not OrderStatus.CANCELLED else "",
                ),
            )
        payment_id = f"PAY_{suffix}"
        paid_at = created + timedelta(minutes=1)
        db.execute(
            """
            INSERT INTO payments(payment_id, order_no, channel, amount_cents,
                                 status, paid_at, transaction_no)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payment_id,
                order_no,
                "微信支付",
                total_cents,
                payment_status.value,
                datetime_text(paid_at),
                f"TXN{order_no[-8:]}",
            ),
        )
        if refunded:
            db.execute(
                """
                INSERT INTO refunds(refund_id, order_no, payment_id, amount_cents,
                                    reason, status, channel, created_at, refunded_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    f"REF_{suffix}",
                    order_no,
                    payment_id,
                    total_cents,
                    cancel_reason or "订单取消",
                    RefundStatus.REFUNDED.value,
                    "微信支付",
                    datetime_text(created + timedelta(minutes=5)),
                    datetime_text(created + timedelta(minutes=6)),
                ),
            )
        _seed_status_changes(db, order_no, status, created, customer_id)
        if delivery_status is not None:
            distance = round(1.2 + int(suffix) * 0.17, 2)
            task_id = f"TSK_{suffix}"
            accepted_at = created + timedelta(minutes=20) if delivery_status is not DeliveryStatus.UNASSIGNED else None
            picked_at = (
                created + timedelta(minutes=28)
                if delivery_status in (DeliveryStatus.DELIVERING, DeliveryStatus.COMPLETED)
                else None
            )
            delivered_at = created + timedelta(minutes=45) if delivery_status is DeliveryStatus.COMPLETED else None
            db.execute(
                """
                INSERT INTO delivery_tasks(task_id, order_no, store_id, courier_id,
                                           allocation_method, status, created_at,
                                           accepted_at, picked_at, delivered_at,
                                           failed_reason, distance_km, area_code)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task_id,
                    order_no,
                    store_id,
                    courier,
                    AllocationMethod.GRAB.value,
                    delivery_status.value,
                    datetime_text(created + timedelta(minutes=10)),
                    datetime_text(accepted_at),
                    datetime_text(picked_at),
                    datetime_text(delivered_at),
                    "",
                    distance,
                    store[8],
                ),
            )


def _seed_status_changes(
    db: Database,
    order_no: str,
    status: OrderStatus,
    created: datetime,
    customer_id: str,
) -> None:
    path = {
        OrderStatus.PENDING_ACCEPT: [OrderStatus.PENDING_ACCEPT],
        OrderStatus.PREPARING: [OrderStatus.PENDING_ACCEPT, OrderStatus.PREPARING],
        OrderStatus.PENDING_DELIVERY: [
            OrderStatus.PENDING_ACCEPT,
            OrderStatus.PREPARING,
            OrderStatus.PENDING_DELIVERY,
        ],
        OrderStatus.PENDING_PICKUP: [
            OrderStatus.PENDING_ACCEPT,
            OrderStatus.PREPARING,
            OrderStatus.PENDING_DELIVERY,
            OrderStatus.PENDING_PICKUP,
        ],
        OrderStatus.DELIVERING: [
            OrderStatus.PENDING_ACCEPT,
            OrderStatus.PREPARING,
            OrderStatus.PENDING_DELIVERY,
            OrderStatus.PENDING_PICKUP,
            OrderStatus.DELIVERING,
        ],
        OrderStatus.COMPLETED: [
            OrderStatus.PENDING_ACCEPT,
            OrderStatus.PREPARING,
            OrderStatus.PENDING_DELIVERY,
            OrderStatus.PENDING_PICKUP,
            OrderStatus.DELIVERING,
            OrderStatus.COMPLETED,
        ],
        OrderStatus.CANCELLED: [OrderStatus.PENDING_ACCEPT, OrderStatus.CANCELLED],
    }[status]
    previous = path[0]
    db.execute(
        """
        INSERT INTO order_status_changes(order_no, from_status, to_status,
                                         changed_at, operator_id, operator_name, reason)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (order_no, previous.value, previous.value, datetime_text(created), customer_id, "顾客", "创建订单"),
    )
    for index in range(1, len(path)):
        current = path[index]
        db.execute(
            """
            INSERT INTO order_status_changes(order_no, from_status, to_status,
                                             changed_at, operator_id, operator_name, reason)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                order_no,
                previous.value,
                current.value,
                datetime_text(created + timedelta(minutes=index * 5)),
                "system",
                "系统",
                "",
            ),
        )
        previous = current


def _seed_logs(db: Database) -> None:
    logs = [
        ("u_admin", "赵敏", "甜心烘焙", "暂停营业", "成功", "卫生检查不合格，限期整改", 2),
        ("u_admin", "赵敏", "芒果班戟", "下架菜品", "成功", "原料信息不完整", 3),
        ("u_mer1", "王强", "香辣牛肉面", "修改库存", "成功", "补货 20 份", 4),
    ]
    for operator_id, name, target, action, result, reason, days_ago in logs:
        db.execute(
            """
            INSERT INTO operation_logs(operator_id, operator_name, operated_at,
                                       target, action, result, reason)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                operator_id,
                name,
                datetime_text(now() - timedelta(days=days_ago)),
                target,
                action,
                result,
                reason,
            ),
        )
    notices = [
        ("u_cust1", "订单通知", "您的订单已完成，感谢使用。"),
        ("u_mer1", "新订单提醒", "您有一笔新的待接单订单。"),
        ("u_cour1", "配送提醒", "您有一单待取餐。"),
    ]
    for user_id, notice_type, content in notices:
        db.execute(
            """
            INSERT INTO notifications(user_id, notice_type, content, created_at, result)
            VALUES (?, ?, ?, ?, ?)
            """,
            (user_id, notice_type, content, datetime_text(now() - timedelta(minutes=5)), "已发送"),
        )
