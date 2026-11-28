"""站内通知服务。

真实系统会对接短信、推送等外部渠道；本实现把通知落库，
界面在订单详情和后台日志中可查看。
"""

from __future__ import annotations

from backend.data.audit_repo import NotificationRepository
from shared.domain.models import NotificationRecord, now


class NotificationService:
    """站内通知。"""

    def __init__(self, repository: NotificationRepository) -> None:
        self.repository = repository

    def notify(self, user_id: str, notice_type: str, content: str) -> None:
        """发送一条站内通知。"""
        self.repository.add(
            NotificationRecord(
                notification_id=0,
                user_id=user_id,
                notice_type=notice_type,
                content=content,
                created_at=now(),
                result="已发送",
            )
        )

    def list_for_user(self, user_id: str, limit: int = 100) -> list[NotificationRecord]:
        return self.repository.list_by_user(user_id, limit)

    def list_all(self, limit: int = 200) -> list[NotificationRecord]:
        return self.repository.list_all(limit)
