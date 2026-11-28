"""购物车仓储。

购物车与店铺绑定：同一顾客在同一家店铺只有一个购物车，
这样可以保证一次结算只对应一套配送费与履约规则。
"""

from __future__ import annotations

from backend.data.database import Database
from backend.data.mappers import datetime_text, row_to_cart, row_to_dish
from shared.domain.ids import new_cart_id
from shared.domain.models import Cart, CartLine, now

_LINE_SELECT = """
SELECT d.*, c.name AS category_name, s.name AS store_name,
       s.status AS store_status, ci.quantity AS cart_quantity
FROM cart_items ci
JOIN dishes d ON d.dish_id = ci.dish_id
JOIN categories c ON c.category_id = d.category_id
JOIN stores s ON s.store_id = d.store_id
WHERE ci.cart_id = ?
ORDER BY ci.added_at, d.name
"""


class CartRepository:
    """购物车与购物车明细仓储。"""

    def __init__(self, db: Database) -> None:
        self.db = db

    def get(self, cart_id: str) -> Cart | None:
        row = self.db.query_one("SELECT * FROM carts WHERE cart_id = ?", (cart_id,))
        return row_to_cart(row) if row else None

    def get_by_customer_store(self, customer_id: str, store_id: str) -> Cart | None:
        row = self.db.query_one(
            "SELECT * FROM carts WHERE customer_id = ? AND store_id = ?",
            (customer_id, store_id),
        )
        return row_to_cart(row) if row else None

    def list_by_customer(self, customer_id: str) -> list[Cart]:
        rows = self.db.query_all(
            "SELECT * FROM carts WHERE customer_id = ? ORDER BY created_at",
            (customer_id,),
        )
        return [row_to_cart(row) for row in rows]

    def get_or_create(self, customer_id: str, store_id: str) -> Cart:
        existing = self.get_by_customer_store(customer_id, store_id)
        if existing:
            return existing
        cart = Cart(
            cart_id=new_cart_id(),
            customer_id=customer_id,
            store_id=store_id,
            created_at=now(),
        )
        self.db.execute(
            """
            INSERT OR IGNORE INTO carts(cart_id, customer_id, store_id, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (cart.cart_id, cart.customer_id, cart.store_id, datetime_text(cart.created_at)),
        )
        created = self.get_by_customer_store(customer_id, store_id)
        if created is None:
            raise RuntimeError("购物车创建失败")
        return created

    def get_lines(self, cart_id: str) -> list[CartLine]:
        rows = self.db.query_all(_LINE_SELECT, (cart_id,))
        return [CartLine(dish=row_to_dish(row), quantity=row["cart_quantity"]) for row in rows]

    def add_item(self, cart_id: str, dish_id: str, quantity: int) -> None:
        self.db.execute(
            """
            INSERT INTO cart_items(cart_id, dish_id, quantity, added_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(cart_id, dish_id)
            DO UPDATE SET quantity = quantity + excluded.quantity
            """,
            (cart_id, dish_id, quantity, datetime_text(now())),
        )

    def set_quantity(self, cart_id: str, dish_id: str, quantity: int) -> None:
        if quantity <= 0:
            self.remove_item(cart_id, dish_id)
            return
        self.db.execute(
            "UPDATE cart_items SET quantity = ? WHERE cart_id = ? AND dish_id = ?",
            (quantity, cart_id, dish_id),
        )

    def remove_item(self, cart_id: str, dish_id: str) -> None:
        self.db.execute(
            "DELETE FROM cart_items WHERE cart_id = ? AND dish_id = ?",
            (cart_id, dish_id),
        )

    def clear(self, cart_id: str) -> None:
        self.db.execute("DELETE FROM cart_items WHERE cart_id = ?", (cart_id,))

    def delete(self, cart_id: str) -> None:
        """删除购物车及其明细；下单成功后调用，避免残留空购物车。"""
        self.db.execute("DELETE FROM cart_items WHERE cart_id = ?", (cart_id,))
        self.db.execute("DELETE FROM carts WHERE cart_id = ?", (cart_id,))

    def item_quantity(self, cart_id: str, dish_id: str) -> int:
        value = self.db.scalar(
            "SELECT quantity FROM cart_items WHERE cart_id = ? AND dish_id = ?",
            (cart_id, dish_id),
        )
        return int(value or 0)

    def total_quantity(self, cart_id: str) -> int:
        value = self.db.scalar(
            "SELECT COALESCE(SUM(quantity), 0) FROM cart_items WHERE cart_id = ?",
            (cart_id,),
        )
        return int(value or 0)
