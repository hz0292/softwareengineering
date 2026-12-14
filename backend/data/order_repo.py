"""订单、支付、退款与状态轨迹仓储。"""

from __future__ import annotations

from backend.data.database import Database
from backend.data.mappers import (
    datetime_text,
    row_to_order,
    row_to_order_item,
    row_to_payment,
    row_to_refund,
    row_to_status_change,
)
from backend.data.search import like_pattern
from shared.domain.enums import OrderStatus, PaymentStatus, RefundStatus
from shared.domain.models import (
    DishRanking,
    Order,
    OrderItem,
    OrderStatusChange,
    PaymentRecord,
    RefundRecord,
    StoreRanking,
)
from shared.domain.money import Money

_ORDER_SELECT = """
SELECT o.*, s.name AS store_name, u.name AS customer_name
FROM orders o
JOIN stores s ON s.store_id = o.store_id
JOIN users u ON u.user_id = o.customer_id
"""


def _date_filter(date_from: str, date_to: str, alias: str = "o") -> tuple[str, list[str]]:
    """构造日期过滤条件。"""
    clauses: list[str] = []
    params: list[str] = []
    if date_from:
        clauses.append(f"{alias}.created_at >= ?")
        params.append(f"{date_from}T00:00:00")
    if date_to:
        clauses.append(f"{alias}.created_at <= ?")
        params.append(f"{date_to}T23:59:59")
    return " AND ".join(clauses), params


class OrderRepository:
    """订单聚合仓储。"""

    def __init__(self, db: Database) -> None:
        self.db = db

    def add(self, order: Order) -> None:
        self.db.execute(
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
                order.order_no,
                order.customer_id,
                order.store_id,
                datetime_text(order.created_at),
                order.goods_amount.cents,
                order.delivery_fee.cents,
                order.total_amount.cents,
                order.status.value,
                order.payment_status.value,
                order.refund_status.value if order.refund_status else None,
                order.address_snapshot,
                order.contact_snapshot,
                order.phone_snapshot,
                order.region_code,
                order.longitude,
                order.latitude,
                order.remark,
                order.cancel_reason,
                datetime_text(order.completed_at),
            ),
        )

    def add_items(self, items: list[OrderItem]) -> None:
        self.db.executemany(
            """
            INSERT INTO order_items(order_no, dish_id, dish_name, category_name,
                                    unit_price_cents, quantity, amount_cents, remark)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    item.order_no,
                    item.dish_id,
                    item.dish_name,
                    item.category_name,
                    item.unit_price.cents,
                    item.quantity,
                    item.amount.cents,
                    item.remark,
                )
                for item in items
            ],
        )

    def get(self, order_no: str) -> Order | None:
        row = self.db.query_one(f"{_ORDER_SELECT} WHERE o.order_no = ?", (order_no,))
        return row_to_order(row) if row else None

    def list_items(self, order_no: str) -> list[OrderItem]:
        rows = self.db.query_all(
            "SELECT * FROM order_items WHERE order_no = ? ORDER BY id", (order_no,)
        )
        return [row_to_order_item(row) for row in rows]

    def list_by_customer(
        self,
        customer_id: str,
        keyword: str = "",
        status: OrderStatus | None = None,
        date_from: str = "",
        date_to: str = "",
    ) -> list[Order]:
        clauses = ["o.customer_id = ?"]
        params: list[object] = [customer_id]
        if keyword:
            clauses.append("(o.order_no LIKE ? OR s.name LIKE ?)")
            like = like_pattern(keyword)
            params.extend([like, like])
        if status is not None:
            clauses.append("o.status = ?")
            params.append(status.value)
        date_sql, date_params = _date_filter(date_from, date_to)
        if date_sql:
            clauses.append(date_sql)
            params.extend(date_params)
        rows = self.db.query_all(
            f"{_ORDER_SELECT} WHERE {' AND '.join(clauses)} ORDER BY o.created_at DESC",
            params,
        )
        return [row_to_order(row) for row in rows]

    def list_by_store(
        self,
        store_id: str,
        status: OrderStatus | None = None,
        keyword: str = "",
    ) -> list[Order]:
        clauses = ["o.store_id = ?"]
        params: list[object] = [store_id]
        if status is not None:
            clauses.append("o.status = ?")
            params.append(status.value)
        if keyword:
            clauses.append("(o.order_no LIKE ? OR o.contact_snapshot LIKE ?)")
            like = like_pattern(keyword)
            params.extend([like, like])
        rows = self.db.query_all(
            f"{_ORDER_SELECT} WHERE {' AND '.join(clauses)} ORDER BY o.created_at DESC",
            params,
        )
        return [row_to_order(row) for row in rows]

    def search(
        self,
        keyword: str = "",
        status: OrderStatus | None = None,
        date_from: str = "",
        date_to: str = "",
        store_id: str | None = None,
        limit: int = 300,
    ) -> list[Order]:
        clauses: list[str] = []
        params: list[object] = []
        if keyword:
            clauses.append(
                "(o.order_no LIKE ? OR s.name LIKE ? OR u.name LIKE ? OR o.contact_snapshot LIKE ?)"
            )
            like = like_pattern(keyword)
            params.extend([like, like, like, like])
        if status is not None:
            clauses.append("o.status = ?")
            params.append(status.value)
        if store_id:
            clauses.append("o.store_id = ?")
            params.append(store_id)
        date_sql, date_params = _date_filter(date_from, date_to)
        if date_sql:
            clauses.append(date_sql)
            params.extend(date_params)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self.db.query_all(
            f"{_ORDER_SELECT} {where} ORDER BY o.created_at DESC LIMIT ?",
            [*params, limit],
        )
        return [row_to_order(row) for row in rows]

    def update_status(
        self,
        order_no: str,
        status: OrderStatus,
        *,
        cancel_reason: str | None = None,
        completed_at: object = None,
    ) -> None:
        fields = ["status = ?"]
        params: list[object] = [status.value]
        if cancel_reason is not None:
            fields.append("cancel_reason = ?")
            params.append(cancel_reason)
        if completed_at is not None:
            fields.append("completed_at = ?")
            params.append(datetime_text(completed_at))  # type: ignore[arg-type]
        params.append(order_no)
        self.db.execute(f"UPDATE orders SET {', '.join(fields)} WHERE order_no = ?", params)

    def update_payment_status(self, order_no: str, status: PaymentStatus) -> None:
        self.db.execute(
            "UPDATE orders SET payment_status = ? WHERE order_no = ?",
            (status.value, order_no),
        )

    def update_refund_status(self, order_no: str, status: RefundStatus | None) -> None:
        self.db.execute(
            "UPDATE orders SET refund_status = ? WHERE order_no = ?",
            (status.value if status else None, order_no),
        )

    def add_status_change(self, change: OrderStatusChange) -> None:
        self.db.execute(
            """
            INSERT INTO order_status_changes(order_no, from_status, to_status,
                                             changed_at, operator_id, operator_name, reason)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                change.order_no,
                change.from_status.value,
                change.to_status.value,
                datetime_text(change.changed_at),
                change.operator_id,
                change.operator_name,
                change.reason,
            ),
        )

    def list_status_changes(self, order_no: str) -> list[OrderStatusChange]:
        rows = self.db.query_all(
            "SELECT * FROM order_status_changes WHERE order_no = ? ORDER BY record_id",
            (order_no,),
        )
        return [row_to_status_change(row) for row in rows]

    def count_by_status(self, store_id: str) -> dict[OrderStatus, int]:
        rows = self.db.query_all(
            "SELECT status, COUNT(*) AS total FROM orders WHERE store_id = ? GROUP BY status",
            (store_id,),
        )
        result = {status: 0 for status in OrderStatus}
        for row in rows:
            result[OrderStatus.from_value(row["status"])] = row["total"]
        return result

    def count_items(self, order_no: str) -> int:
        value = self.db.scalar(
            "SELECT COALESCE(SUM(quantity), 0) FROM order_items WHERE order_no = ?",
            (order_no,),
        )
        return int(value or 0)

    def stats_counts(self, date_from: str, date_to: str) -> tuple[int, int, int]:
        """返回（订单量，销售额分，有效订单量）。"""
        date_sql, date_params = _date_filter(date_from, date_to)
        where = f"WHERE {date_sql}" if date_sql else ""
        row = self.db.query_one(
            f"""
            SELECT COUNT(*) AS total,
                   COALESCE(SUM(CASE WHEN status = ? THEN total_cents ELSE 0 END), 0) AS sales,
                   SUM(CASE WHEN status = ? THEN 1 ELSE 0 END) AS valid
            FROM orders o {where}
            """,
            [OrderStatus.COMPLETED.value, OrderStatus.COMPLETED.value, *date_params],
        )
        if row is None:
            return 0, 0, 0
        return int(row["total"] or 0), int(row["sales"] or 0), int(row["valid"] or 0)

    def store_rankings(
        self, date_from: str, date_to: str, limit: int = 10
    ) -> list[StoreRanking]:
        date_sql, date_params = _date_filter(date_from, date_to)
        clauses = ["o.status = ?"]
        params: list[object] = [OrderStatus.COMPLETED.value]
        if date_sql:
            clauses.append(date_sql)
            params.extend(date_params)
        rows = self.db.query_all(
            f"""
            SELECT o.store_id, s.name AS store_name, COUNT(*) AS order_count,
                   SUM(o.total_cents) AS sales_cents
            FROM orders o
            JOIN stores s ON s.store_id = o.store_id
            WHERE {' AND '.join(clauses)}
            GROUP BY o.store_id, s.name
            ORDER BY sales_cents DESC, order_count DESC
            LIMIT ?
            """,
            [*params, limit],
        )
        return [
            StoreRanking(
                rank=index,
                store_id=row["store_id"],
                store_name=row["store_name"],
                order_count=row["order_count"],
                sales_amount=Money.from_cents(row["sales_cents"] or 0),
            )
            for index, row in enumerate(rows, start=1)
        ]

    def dish_rankings(
        self, date_from: str, date_to: str, limit: int = 5
    ) -> list[DishRanking]:
        date_sql, date_params = _date_filter(date_from, date_to)
        clauses = ["o.status = ?"]
        params: list[object] = [OrderStatus.COMPLETED.value]
        if date_sql:
            clauses.append(date_sql)
            params.extend(date_params)
        rows = self.db.query_all(
            f"""
            SELECT oi.dish_name, s.name AS store_name, SUM(oi.quantity) AS quantity
            FROM order_items oi
            JOIN orders o ON o.order_no = oi.order_no
            JOIN stores s ON s.store_id = o.store_id
            WHERE {' AND '.join(clauses)}
            GROUP BY oi.dish_name, s.name
            ORDER BY quantity DESC
            LIMIT ?
            """,
            [*params, limit],
        )
        return [
            DishRanking(
                rank=index,
                dish_name=row["dish_name"],
                store_name=row["store_name"],
                quantity=row["quantity"],
            )
            for index, row in enumerate(rows, start=1)
        ]


class PaymentRepository:
    """支付记录仓储。"""

    def __init__(self, db: Database) -> None:
        self.db = db

    def add(self, payment: PaymentRecord) -> None:
        self.db.execute(
            """
            INSERT INTO payments(payment_id, order_no, channel, amount_cents,
                                 status, paid_at, transaction_no)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payment.payment_id,
                payment.order_no,
                payment.channel,
                payment.amount.cents,
                payment.status.value,
                datetime_text(payment.paid_at),
                payment.transaction_no,
            ),
        )

    def get_by_order(self, order_no: str) -> PaymentRecord | None:
        row = self.db.query_one("SELECT * FROM payments WHERE order_no = ?", (order_no,))
        return row_to_payment(row) if row else None

    def update_status(
        self,
        order_no: str,
        status: PaymentStatus,
        *,
        paid_at: object = None,
        transaction_no: str | None = None,
        channel: str | None = None,
    ) -> None:
        fields = ["status = ?"]
        params: list[object] = [status.value]
        if channel is not None:
            fields.append("channel = ?")
            params.append(channel)
        if paid_at is not None:
            fields.append("paid_at = ?")
            params.append(datetime_text(paid_at))  # type: ignore[arg-type]
        if transaction_no is not None:
            fields.append("transaction_no = ?")
            params.append(transaction_no)
        params.append(order_no)
        self.db.execute(f"UPDATE payments SET {', '.join(fields)} WHERE order_no = ?", params)


class RefundRepository:
    """退款记录仓储。"""

    def __init__(self, db: Database) -> None:
        self.db = db

    def add(self, refund: RefundRecord) -> None:
        self.db.execute(
            """
            INSERT INTO refunds(refund_id, order_no, payment_id, amount_cents,
                                reason, status, channel, created_at, refunded_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                refund.refund_id,
                refund.order_no,
                refund.payment_id,
                refund.amount.cents,
                refund.reason,
                refund.status.value,
                refund.channel,
                datetime_text(refund.created_at),
                datetime_text(refund.refunded_at),
            ),
        )

    def get_by_order(self, order_no: str) -> RefundRecord | None:
        row = self.db.query_one(
            "SELECT * FROM refunds WHERE order_no = ? ORDER BY created_at DESC LIMIT 1",
            (order_no,),
        )
        return row_to_refund(row) if row else None

    def update_status(
        self,
        order_no: str,
        status: RefundStatus,
        *,
        refunded_at: object = None,
    ) -> None:
        fields = ["status = ?"]
        params: list[object] = [status.value]
        if refunded_at is not None:
            fields.append("refunded_at = ?")
            params.append(datetime_text(refunded_at))  # type: ignore[arg-type]
        params.append(order_no)
        self.db.execute(
            f"UPDATE refunds SET {', '.join(fields)} WHERE order_no = ?", params
        )

    def count_refunds(self, date_from: str, date_to: str) -> int:
        date_sql, date_params = _date_filter(date_from, date_to, alias="r")
        where = f"WHERE {date_sql}" if date_sql else ""
        value = self.db.scalar(f"SELECT COUNT(*) FROM refunds r {where}", date_params)
        return int(value or 0)
