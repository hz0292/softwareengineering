"""操作日志服务。"""

from __future__ import annotations

from backend.data.audit_repo import OperationLogRepository
from shared.domain.models import OperationLog, User, now


class AuditService:
    """记录关键操作，供平台追溯。"""

    def __init__(self, repository: OperationLogRepository) -> None:
        self.repository = repository

    def log(
        self,
        operator: User | None,
        target: str,
        action: str,
        result: str = "成功",
        reason: str = "",
    ) -> None:
        """写入一条只追加的操作日志。"""
        self.repository.add(
            OperationLog(
                log_id=0,
                operator_id=operator.user_id if operator else "system",
                operator_name=operator.name if operator else "系统",
                operated_at=now(),
                target=target,
                action=action,
                result=result,
                reason=reason,
            )
        )

    def list_logs(
        self,
        keyword: str = "",
        date_from: str = "",
        date_to: str = "",
        limit: int = 300,
    ) -> list[OperationLog]:
        return self.repository.list_logs(keyword, date_from, date_to, limit)
