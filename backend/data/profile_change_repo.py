"""店铺与骑手资料变更申请的仓储。

一条申请保存「提交后的资料」和「提交前的快照」，管理员审批通过后
才把 payload 写回正式档案，因此数据库中的最终值始终经过审核。
"""

from __future__ import annotations

import json

from backend.data.database import Database
from backend.data.mappers import datetime_text, row_to_profile_change
from shared.domain.enums import ProfileChangeStatus, ProfileChangeTarget
from shared.domain.models import ProfileChangeRequest


class ProfileChangeRepository:
    """资料变更申请的增删查改。"""

    def __init__(self, db: Database) -> None:
        self.db = db

    def add(self, request: ProfileChangeRequest) -> None:
        self.db.execute(
            """
            INSERT INTO profile_changes(
                request_id, target_type, target_id, target_name, requester_id,
                requester_name, payload, before_snapshot, status, created_at,
                reviewed_by, reviewed_by_name, reviewed_at, review_note
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                request.request_id,
                request.target_type.value,
                request.target_id,
                request.target_name,
                request.requester_id,
                request.requester_name,
                _dump(request.payload),
                _dump(request.before),
                request.status.value,
                datetime_text(request.created_at),
                request.reviewed_by,
                request.reviewed_by_name,
                datetime_text(request.reviewed_at),
                request.review_note,
            ),
        )

    def update_pending(self, request: ProfileChangeRequest) -> bool:
        """覆盖尚未审核的申请，避免同一对象堆叠多条待审记录。"""
        cursor = self.db.execute(
            """
            UPDATE profile_changes
            SET target_name = ?, requester_id = ?, requester_name = ?,
                payload = ?, before_snapshot = ?, created_at = ?
            WHERE request_id = ? AND status = ?
            """,
            (
                request.target_name,
                request.requester_id,
                request.requester_name,
                _dump(request.payload),
                _dump(request.before),
                datetime_text(request.created_at),
                request.request_id,
                ProfileChangeStatus.PENDING.value,
            ),
        )
        return cursor.rowcount > 0

    def get(self, request_id: str) -> ProfileChangeRequest | None:
        row = self.db.query_one(
            "SELECT * FROM profile_changes WHERE request_id = ?", (request_id,)
        )
        return row_to_profile_change(row) if row else None

    def find_pending(
        self, target_type: ProfileChangeTarget, target_id: str
    ) -> ProfileChangeRequest | None:
        row = self.db.query_one(
            """
            SELECT * FROM profile_changes
            WHERE target_type = ? AND target_id = ? AND status = ?
            ORDER BY created_at DESC LIMIT 1
            """,
            (target_type.value, target_id, ProfileChangeStatus.PENDING.value),
        )
        return row_to_profile_change(row) if row else None

    def list_by_status(
        self, status: ProfileChangeStatus | None = None
    ) -> list[ProfileChangeRequest]:
        if status is None:
            rows = self.db.query_all(
                "SELECT * FROM profile_changes ORDER BY created_at DESC"
            )
        else:
            rows = self.db.query_all(
                """
                SELECT * FROM profile_changes
                WHERE status = ? ORDER BY created_at DESC
                """,
                (status.value,),
            )
        return [row_to_profile_change(row) for row in rows]

    def mark_reviewed(
        self,
        request_id: str,
        status: ProfileChangeStatus,
        reviewer_id: str,
        reviewer_name: str,
        note: str,
    ) -> bool:
        """条件更新：只有仍待审核的申请才能被处理。"""
        cursor = self.db.execute(
            """
            UPDATE profile_changes
            SET status = ?, reviewed_by = ?, reviewed_by_name = ?,
                reviewed_at = datetime('now', 'localtime'), review_note = ?
            WHERE request_id = ? AND status = ?
            """,
            (
                status.value,
                reviewer_id,
                reviewer_name,
                note,
                request_id,
                ProfileChangeStatus.PENDING.value,
            ),
        )
        return cursor.rowcount > 0


def _dump(value: dict[str, object]) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)
