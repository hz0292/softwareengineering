"""通知与操作日志仓储。"""

from __future__ import annotations

from backend.data.database import Database
from backend.data.mappers import datetime_text, row_to_log, row_to_notification
from backend.data.search import like_pattern
from shared.domain.models import NotificationRecord, OperationLog


class NotificationRepository:
    """站内通知仓储。"""

    def __init__(self, db: Database) -> None:
        self.db = db

    def add(self, notice: NotificationRecord) -> int:
        cursor = self.db.execute(
            """
            INSERT INTO notifications(user_id, notice_type, content, created_at, result)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                notice.user_id,
                notice.notice_type,
                notice.content,
                datetime_text(notice.created_at),
                notice.result,
            ),
        )
        return int(cursor.lastrowid)

    def list_by_user(self, user_id: str, limit: int = 100) -> list[NotificationRecord]:
        rows = self.db.query_all(
            """
            SELECT * FROM notifications
            WHERE user_id = ?
            ORDER BY created_at DESC, notification_id DESC
            LIMIT ?
            """,
            (user_id, limit),
        )
        return [row_to_notification(row) for row in rows]

    def list_all(self, limit: int = 200) -> list[NotificationRecord]:
        rows = self.db.query_all(
            "SELECT * FROM notifications ORDER BY created_at DESC LIMIT ?", (limit,)
        )
        return [row_to_notification(row) for row in rows]


class OperationLogRepository:
    """操作日志仓储。日志只追加，不提供更新与删除接口。"""

    def __init__(self, db: Database) -> None:
        self.db = db

    def add(self, log: OperationLog) -> int:
        cursor = self.db.execute(
            """
            INSERT INTO operation_logs(operator_id, operator_name, operated_at,
                                       target, action, result, reason)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                log.operator_id,
                log.operator_name,
                datetime_text(log.operated_at),
                log.target,
                log.action,
                log.result,
                log.reason,
            ),
        )
        return int(cursor.lastrowid)

    def list_logs(
        self,
        keyword: str = "",
        date_from: str = "",
        date_to: str = "",
        limit: int = 300,
    ) -> list[OperationLog]:
        clauses: list[str] = []
        params: list[object] = []
        if keyword:
            clauses.append("(target LIKE ? OR action LIKE ? OR operator_name LIKE ? OR reason LIKE ?)")
            like = like_pattern(keyword)
            params.extend([like, like, like, like])
        if date_from:
            clauses.append("operated_at >= ?")
            params.append(f"{date_from}T00:00:00")
        if date_to:
            clauses.append("operated_at <= ?")
            params.append(f"{date_to}T23:59:59")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self.db.query_all(
            f"SELECT * FROM operation_logs {where} ORDER BY log_id DESC LIMIT ?",
            [*params, limit],
        )
        return [row_to_log(row) for row in rows]
