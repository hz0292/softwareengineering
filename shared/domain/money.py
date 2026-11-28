"""金额值对象。

系统内部统一使用「分」为整数存储，避免浮点数累计误差；
对外展示时再格式化为人民币字符串。
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP


@dataclass(frozen=True, order=True)
class Money:
    """不可变金额，单位为分。"""

    cents: int

    def __post_init__(self) -> None:
        if not isinstance(self.cents, int):
            raise TypeError("金额必须使用整数分表示")

    @classmethod
    def zero(cls) -> "Money":
        """零元。"""
        return cls(0)

    @classmethod
    def from_yuan(cls, value: str | int | float | Decimal) -> "Money":
        """从元创建金额，按四舍五入保留两位小数。"""
        amount = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return cls(int(amount * 100))

    @classmethod
    def from_cents(cls, cents: int) -> "Money":
        """从分创建金额。"""
        return cls(int(cents))

    def to_yuan(self) -> Decimal:
        """转换为元。"""
        return (Decimal(self.cents) / Decimal(100)).quantize(Decimal("0.01"))

    def format(self, symbol: str = "¥") -> str:
        """格式化为 ``¥22.00`` 形式；负数写作 ``-¥1.00``。"""
        amount = self.to_yuan()
        sign = "-" if self.cents < 0 else ""
        return f"{sign}{symbol}{abs(amount):.2f}"

    def __add__(self, other: "Money") -> "Money":
        return Money(self.cents + other.cents)

    def __sub__(self, other: "Money") -> "Money":
        return Money(self.cents - other.cents)

    def __mul__(self, quantity: int) -> "Money":
        if not isinstance(quantity, int):
            raise TypeError("金额只能与整数数量相乘")
        return Money(self.cents * quantity)

    def __rmul__(self, quantity: int) -> "Money":
        return self.__mul__(quantity)

    def __bool__(self) -> bool:
        return self.cents != 0
