"""经营统计服务。"""

from __future__ import annotations

from datetime import date, datetime

from backend.data.order_repo import OrderRepository, RefundRepository
from shared.domain.exceptions import ValidationError
from shared.domain.models import StatsSummary
from shared.domain.money import Money


class StatsService:
    """按时间范围汇总订单、销售额、退款与排行。"""

    def __init__(self, orders: OrderRepository, refunds: RefundRepository) -> None:
        self.orders = orders
        self.refunds = refunds

    def summary(self, date_from: str, date_to: str) -> StatsSummary:
        """统计口径：订单量含取消单；销售额与有效订单只认已完成单。"""
        self._validate_range(date_from, date_to)
        order_count, sales_cents, valid_count = self.orders.stats_counts(
            date_from, date_to
        )
        return StatsSummary(
            date_from=date_from,
            date_to=date_to,
            order_count=order_count,
            sales_amount=Money.from_cents(sales_cents),
            refund_count=self.refunds.count_refunds(date_from, date_to),
            valid_order_count=valid_count,
            store_rankings=self.orders.store_rankings(date_from, date_to),
            dish_rankings=self.orders.dish_rankings(date_from, date_to),
        )

    @staticmethod
    def _validate_range(date_from: str, date_to: str) -> None:
        for value in (date_from, date_to):
            if value:
                try:
                    datetime.strptime(value, "%Y-%m-%d")
                except ValueError as exc:
                    raise ValidationError("日期格式应为 YYYY-MM-DD") from exc
        if date_from and date_to and date_from > date_to:
            raise ValidationError("开始日期不能晚于结束日期")

    @staticmethod
    def default_range(days: int = 30) -> tuple[str, str]:
        """返回最近若干天的日期范围。"""
        today = date.today()
        start = today.fromordinal(today.toordinal() - days + 1)
        return start.isoformat(), today.isoformat()
