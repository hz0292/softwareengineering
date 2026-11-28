"""配送任务仓储。

抢单使用单条带条件的 UPDATE 完成，依赖 SQLite 的写锁保证同一任务
只会被一个配送人员抢到。
"""

from __future__ import annotations

from backend.data.database import Database
from backend.data.mappers import datetime_text, row_to_delivery_task
from shared.domain.enums import AllocationMethod, DeliveryStatus
from shared.domain.models import DeliveryTask, now

ACTIVE_DELIVERY_STATUSES = (
    DeliveryStatus.PENDING_ACCEPT,
    DeliveryStatus.PENDING_PICKUP,
    DeliveryStatus.DELIVERING,
)
"""骑手仍占用中的任务状态；这些状态下的骑手不能接新单。"""


class DeliveryTaskRepository:
    """配送任务仓储。"""

    def __init__(self, db: Database) -> None:
        self.db = db

    def add(self, task: DeliveryTask) -> None:
        self.db.execute(
            """
            INSERT INTO delivery_tasks(task_id, order_no, store_id, courier_id,
                                       allocation_method, status, created_at,
                                       accepted_at, picked_at, delivered_at,
                                       failed_reason, distance_km, area_code)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                task.task_id,
                task.order_no,
                task.store_id,
                task.courier_id,
                task.allocation_method.value,
                task.status.value,
                datetime_text(task.created_at),
                datetime_text(task.accepted_at),
                datetime_text(task.picked_at),
                datetime_text(task.delivered_at),
                task.failed_reason,
                task.distance_km,
                task.area_code,
            ),
        )

    def get(self, task_id: str) -> DeliveryTask | None:
        row = self.db.query_one(
            "SELECT * FROM delivery_tasks WHERE task_id = ?", (task_id,)
        )
        return row_to_delivery_task(row) if row else None

    def get_by_order(self, order_no: str) -> DeliveryTask | None:
        row = self.db.query_one(
            "SELECT * FROM delivery_tasks WHERE order_no = ? "
            "ORDER BY created_at DESC, rowid DESC LIMIT 1",
            (order_no,),
        )
        return row_to_delivery_task(row) if row else None

    def list_by_order(self, order_no: str) -> list[DeliveryTask]:
        rows = self.db.query_all(
            "SELECT * FROM delivery_tasks WHERE order_no = ? "
            "ORDER BY created_at, rowid",
            (order_no,),
        )
        return [row_to_delivery_task(row) for row in rows]

    def list_hall(self, area_code: str | None = None, sort: str = "distance") -> list[DeliveryTask]:
        """开放抢单的任务，仅包含已出餐订单。"""
        clauses = ["t.status = ?", "o.status = ?", "t.courier_id IS NULL"]
        params: list[object] = [
            DeliveryStatus.UNASSIGNED.value,
            "待配送",
        ]
        if area_code:
            clauses.append("t.area_code = ?")
            params.append(area_code)
        order_by = {
            "distance": "t.distance_km ASC, t.created_at",
            "amount": "o.total_cents DESC, t.distance_km",
            "newest": "t.created_at DESC",
        }.get(sort, "t.distance_km ASC, t.created_at")
        rows = self.db.query_all(
            f"""
            SELECT t.* FROM delivery_tasks t
            JOIN orders o ON o.order_no = t.order_no
            WHERE {' AND '.join(clauses)}
            ORDER BY {order_by}
            """,
            params,
        )
        return [row_to_delivery_task(row) for row in rows]

    def list_by_courier(
        self, courier_id: str, statuses: list[DeliveryStatus] | None = None
    ) -> list[DeliveryTask]:
        params: list[object] = [courier_id]
        status_sql = ""
        if statuses:
            placeholders = ", ".join("?" for _ in statuses)
            status_sql = f" AND status IN ({placeholders})"
            params.extend(status.value for status in statuses)
        rows = self.db.query_all(
            f"""
            SELECT * FROM delivery_tasks
            WHERE courier_id = ?{status_sql}
            ORDER BY COALESCE(picked_at, accepted_at, created_at) DESC,
                     created_at DESC, rowid DESC
            """,
            params,
        )
        return [row_to_delivery_task(row) for row in rows]

    def count_active_by_courier(self, courier_id: str) -> int:
        """统计骑手尚未完成的配送任务数，用于限制同一时间只接一单。"""
        placeholders = ", ".join("?" for _ in ACTIVE_DELIVERY_STATUSES)
        value = self.db.scalar(
            f"SELECT COUNT(*) FROM delivery_tasks "
            f"WHERE courier_id = ? AND status IN ({placeholders})",
            (courier_id, *(status.value for status in ACTIVE_DELIVERY_STATUSES)),
        )
        return int(value or 0)

    def grab(self, task_id: str, courier_id: str) -> bool:
        """原子抢单：只有仍处于待分配且无骑手的任务能更新成功。"""
        cursor = self.db.execute(
            """
            UPDATE delivery_tasks
            SET courier_id = ?, status = ?, accepted_at = ?
            WHERE task_id = ? AND courier_id IS NULL AND status = ?
            """,
            (
                courier_id,
                DeliveryStatus.PENDING_PICKUP.value,
                datetime_text(now()),
                task_id,
                DeliveryStatus.UNASSIGNED.value,
            ),
        )
        return cursor.rowcount == 1

    def assign(
        self,
        task_id: str,
        courier_id: str,
        method: AllocationMethod,
    ) -> None:
        self.db.execute(
            """
            UPDATE delivery_tasks
            SET courier_id = ?, allocation_method = ?, status = ?, accepted_at = ?
            WHERE task_id = ?
            """,
            (
                courier_id,
                method.value,
                DeliveryStatus.PENDING_PICKUP.value,
                datetime_text(now()),
                task_id,
            ),
        )

    def accept(self, task_id: str, courier_id: str) -> None:
        self.db.execute(
            """
            UPDATE delivery_tasks
            SET status = ?, accepted_at = ?
            WHERE task_id = ? AND courier_id = ? AND status = ?
            """,
            (
                DeliveryStatus.PENDING_PICKUP.value,
                datetime_text(now()),
                task_id,
                courier_id,
                DeliveryStatus.PENDING_ACCEPT.value,
            ),
        )

    def pickup(self, task_id: str, courier_id: str) -> bool:
        cursor = self.db.execute(
            """
            UPDATE delivery_tasks
            SET status = ?, picked_at = ?
            WHERE task_id = ? AND courier_id = ? AND status = ?
            """,
            (
                DeliveryStatus.DELIVERING.value,
                datetime_text(now()),
                task_id,
                courier_id,
                DeliveryStatus.PENDING_PICKUP.value,
            ),
        )
        return cursor.rowcount == 1

    def deliver(self, task_id: str, courier_id: str) -> bool:
        cursor = self.db.execute(
            """
            UPDATE delivery_tasks
            SET status = ?, delivered_at = ?
            WHERE task_id = ? AND courier_id = ? AND status = ?
            """,
            (
                DeliveryStatus.COMPLETED.value,
                datetime_text(now()),
                task_id,
                courier_id,
                DeliveryStatus.DELIVERING.value,
            ),
        )
        return cursor.rowcount == 1

    def mark_failed(self, task_id: str, courier_id: str, reason: str) -> bool:
        cursor = self.db.execute(
            """
            UPDATE delivery_tasks
            SET status = ?, failed_reason = ?
            WHERE task_id = ? AND courier_id = ? AND status = ?
            """,
            (
                DeliveryStatus.FAILED.value,
                reason,
                task_id,
                courier_id,
                DeliveryStatus.DELIVERING.value,
            ),
        )
        return cursor.rowcount == 1

    def list_open(self) -> list[DeliveryTask]:
        rows = self.db.query_all(
            """
            SELECT * FROM delivery_tasks
            WHERE status IN (?, ?, ?, ?)
            ORDER BY created_at DESC
            """,
            (
                DeliveryStatus.UNASSIGNED.value,
                DeliveryStatus.PENDING_ACCEPT.value,
                DeliveryStatus.PENDING_PICKUP.value,
                DeliveryStatus.DELIVERING.value,
            ),
        )
        return [row_to_delivery_task(row) for row in rows]

    def count_open(self) -> int:
        value = self.db.scalar(
            """
            SELECT COUNT(*) FROM delivery_tasks
            WHERE status IN (?, ?, ?, ?)
            """,
            (
                DeliveryStatus.UNASSIGNED.value,
                DeliveryStatus.PENDING_ACCEPT.value,
                DeliveryStatus.PENDING_PICKUP.value,
                DeliveryStatus.DELIVERING.value,
            ),
        )
        return int(value or 0)
