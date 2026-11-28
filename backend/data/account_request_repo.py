"""账号申请仓储：保存注册申请与管理员审批结果。"""

from __future__ import annotations

from backend.data.database import Database
from backend.data.mappers import datetime_text, row_to_account_request
from shared.domain.enums import AccountRequestStatus
from shared.domain.models import AccountRequest, now


class AccountRequestRepository:
    """账号申请表读写。"""

    def __init__(self, db: Database) -> None:
        self.db = db

    def add(self, request: AccountRequest) -> None:
        self.db.execute(
            """
            INSERT INTO account_requests(
                request_id, account, name, phone, role, password_hash, source,
                requester_id, requester_name, status, created_at,
                reviewed_by, reviewed_by_name, reviewed_at, review_note
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                request.request_id,
                request.account,
                request.name,
                request.phone,
                request.role.value,
                request.password_hash,
                request.source.value,
                request.requester_id,
                request.requester_name,
                request.status.value,
                datetime_text(request.created_at),
                request.reviewed_by,
                request.reviewed_by_name,
                datetime_text(request.reviewed_at),
                request.review_note,
            ),
        )

    def get(self, request_id: str) -> AccountRequest | None:
        row = self.db.query_one(
            "SELECT * FROM account_requests WHERE request_id = ?", (request_id,)
        )
        return row_to_account_request(row) if row else None

    def list_all(
        self, status: AccountRequestStatus | None = None
    ) -> list[AccountRequest]:
        if status is None:
            rows = self.db.query_all(
                "SELECT * FROM account_requests ORDER BY created_at DESC, rowid DESC"
            )
        else:
            rows = self.db.query_all(
                "SELECT * FROM account_requests WHERE status = ? "
                "ORDER BY created_at DESC, rowid DESC",
                (status.value,),
            )
        return [row_to_account_request(row) for row in rows]

    def find_pending_by_account(self, account: str) -> AccountRequest | None:
        row = self.db.query_one(
            "SELECT * FROM account_requests WHERE account = ? AND status = ? "
            "ORDER BY created_at DESC LIMIT 1",
            (account, AccountRequestStatus.PENDING.value),
        )
        return row_to_account_request(row) if row else None

    def mark_reviewed(
        self,
        request_id: str,
        status: AccountRequestStatus,
        reviewer_id: str,
        reviewer_name: str,
        note: str,
    ) -> bool:
        """条件更新：只有仍处于待审批的申请才能被处理。"""
        cursor = self.db.execute(
            """
            UPDATE account_requests
            SET status = ?, reviewed_by = ?, reviewed_by_name = ?,
                reviewed_at = ?, review_note = ?
            WHERE request_id = ? AND status = ?
            """,
            (
                status.value,
                reviewer_id,
                reviewer_name,
                datetime_text(now()),
                note,
                request_id,
                AccountRequestStatus.PENDING.value,
            ),
        )
        return cursor.rowcount == 1
