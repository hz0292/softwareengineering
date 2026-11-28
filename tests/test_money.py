"""金额值对象测试。"""

from __future__ import annotations

import unittest
from decimal import Decimal

from shared.domain.money import Money


class MoneyTest(unittest.TestCase):
    def test_from_yuan_and_format(self) -> None:
        self.assertEqual(Money.from_yuan("22.00").cents, 2200)
        self.assertEqual(Money.from_yuan("22").format(), "¥22.00")
        self.assertEqual(Money.from_yuan(Decimal("0.1")).cents, 10)
        self.assertEqual(Money.from_yuan(0.1).cents, 10)

    def test_rounding_half_up(self) -> None:
        self.assertEqual(Money.from_yuan("0.005").cents, 1)
        self.assertEqual(Money.from_yuan("0.004").cents, 0)
        self.assertEqual(Money.from_yuan("19.999").cents, 2000)

    def test_arithmetic(self) -> None:
        first = Money.from_yuan("22.00")
        second = Money.from_yuan("3.00")
        self.assertEqual((first + second).format(), "¥25.00")
        self.assertEqual((first - second).format(), "¥19.00")
        self.assertEqual((first * 3).format(), "¥66.00")
        self.assertEqual((3 * first).format(), "¥66.00")
        self.assertEqual(Money.zero().format(), "¥0.00")

    def test_negative_and_comparison(self) -> None:
        self.assertLess(Money.from_cents(100), Money.from_cents(200))
        self.assertEqual(Money.from_cents(-100).format(), "-¥1.00")
        self.assertFalse(Money.zero())
        self.assertTrue(Money.from_cents(1))

    def test_invalid_types(self) -> None:
        with self.assertRaises(TypeError):
            Money(1.5)  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            _ = Money.from_cents(100) * 1.5  # type: ignore[operator]

    def test_to_yuan(self) -> None:
        self.assertEqual(Money.from_cents(1234).to_yuan(), Decimal("12.34"))


if __name__ == "__main__":
    unittest.main()
