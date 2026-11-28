"""店铺、配送范围、分类与菜品仓储。"""

from __future__ import annotations

from backend.data.database import Database
from backend.data.mappers import (
    datetime_text,
    row_to_category,
    row_to_delivery_range,
    row_to_dish,
    row_to_store,
)
from shared.domain.enums import BusinessStatus, ShelfStatus
from shared.domain.models import Category, DeliveryRange, Dish, Store, now

_DISH_SELECT = """
SELECT d.*, c.name AS category_name, s.name AS store_name,
       s.status AS store_status
FROM dishes d
JOIN categories c ON c.category_id = d.category_id
JOIN stores s ON s.store_id = d.store_id
"""


class StoreRepository:
    """店铺仓储。"""

    def __init__(self, db: Database) -> None:
        self.db = db

    def get(self, store_id: str) -> Store | None:
        row = self.db.query_one("SELECT * FROM stores WHERE store_id = ?", (store_id,))
        return row_to_store(row) if row else None

    def list_all(
        self,
        keyword: str = "",
        status: BusinessStatus | None = None,
    ) -> list[Store]:
        clauses: list[str] = []
        params: list[object] = []
        if keyword:
            clauses.append("(name LIKE ? OR address LIKE ?)")
            params.extend([f"%{keyword}%", f"%{keyword}%"])
        if status is not None:
            clauses.append("status = ?")
            params.append(status.value)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self.db.query_all(
            f"SELECT * FROM stores {where} ORDER BY sales DESC, name", params
        )
        return [row_to_store(row) for row in rows]

    def list_by_merchant(self, merchant_id: str) -> list[Store]:
        rows = self.db.query_all(
            "SELECT * FROM stores WHERE merchant_id = ? ORDER BY name", (merchant_id,)
        )
        return [row_to_store(row) for row in rows]

    def add(self, store: Store) -> None:
        self.db.execute(
            """
            INSERT INTO stores(store_id, merchant_id, name, business_hours, contact,
                               status, sales, address, region_code, longitude,
                               latitude, violation_count, description)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                store.store_id,
                store.merchant_id,
                store.name,
                store.business_hours,
                store.contact,
                store.status.value,
                store.sales,
                store.address,
                store.region_code,
                store.longitude,
                store.latitude,
                store.violation_count,
                store.description,
            ),
        )

    def update_profile(self, store: Store) -> None:
        self.db.execute(
            """
            UPDATE stores
            SET name = ?, business_hours = ?, contact = ?, address = ?,
                region_code = ?, longitude = ?, latitude = ?, description = ?
            WHERE store_id = ?
            """,
            (
                store.name,
                store.business_hours,
                store.contact,
                store.address,
                store.region_code,
                store.longitude,
                store.latitude,
                store.description,
                store.store_id,
            ),
        )

    def update_status(self, store_id: str, status: BusinessStatus) -> None:
        self.db.execute(
            "UPDATE stores SET status = ? WHERE store_id = ?", (status.value, store_id)
        )

    def increment_sales(self, store_id: str, amount: int = 1) -> None:
        self.db.execute(
            "UPDATE stores SET sales = sales + ? WHERE store_id = ?", (amount, store_id)
        )

    def increment_violation(self, store_id: str) -> None:
        self.db.execute(
            "UPDATE stores SET violation_count = violation_count + 1 WHERE store_id = ?",
            (store_id,),
        )


class DeliveryRangeRepository:
    """配送范围仓储。"""

    def __init__(self, db: Database) -> None:
        self.db = db

    def get(self, range_id: str) -> DeliveryRange | None:
        row = self.db.query_one(
            "SELECT * FROM delivery_ranges WHERE range_id = ?", (range_id,)
        )
        return row_to_delivery_range(row) if row else None

    def list_by_store(self, store_id: str) -> list[DeliveryRange]:
        rows = self.db.query_all(
            "SELECT * FROM delivery_ranges WHERE store_id = ? ORDER BY area_name",
            (store_id,),
        )
        return [row_to_delivery_range(row) for row in rows]

    def add(self, delivery_range: DeliveryRange) -> None:
        self.db.execute(
            """
            INSERT INTO delivery_ranges(range_id, store_id, region_code,
                                        area_name, max_distance_km)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                delivery_range.range_id,
                delivery_range.store_id,
                delivery_range.region_code,
                delivery_range.area_name,
                delivery_range.max_distance_km,
            ),
        )

    def delete(self, range_id: str, store_id: str) -> None:
        self.db.execute(
            "DELETE FROM delivery_ranges WHERE range_id = ? AND store_id = ?",
            (range_id, store_id),
        )


class CategoryRepository:
    """菜品分类仓储。"""

    def __init__(self, db: Database) -> None:
        self.db = db

    def get(self, category_id: str) -> Category | None:
        row = self.db.query_one(
            "SELECT * FROM categories WHERE category_id = ?", (category_id,)
        )
        return row_to_category(row) if row else None

    def list_by_store(self, store_id: str) -> list[Category]:
        rows = self.db.query_all(
            "SELECT * FROM categories WHERE store_id = ? ORDER BY sort_order, name",
            (store_id,),
        )
        return [row_to_category(row) for row in rows]

    def list_all(self) -> list[Category]:
        rows = self.db.query_all("SELECT * FROM categories ORDER BY name")
        return [row_to_category(row) for row in rows]

    def add(self, category: Category) -> None:
        self.db.execute(
            """
            INSERT INTO categories(category_id, store_id, name, sort_order)
            VALUES (?, ?, ?, ?)
            """,
            (
                category.category_id,
                category.store_id,
                category.name,
                category.sort_order,
            ),
        )

    def rename(self, category_id: str, name: str) -> None:
        self.db.execute(
            "UPDATE categories SET name = ? WHERE category_id = ?", (name, category_id)
        )


class DishRepository:
    """菜品仓储，包含库存的原子扣减与回补。"""

    def __init__(self, db: Database) -> None:
        self.db = db

    def get(self, dish_id: str) -> Dish | None:
        row = self.db.query_one(f"{_DISH_SELECT} WHERE d.dish_id = ?", (dish_id,))
        return row_to_dish(row) if row else None

    def search(
        self,
        keyword: str = "",
        category_id: str | None = None,
        sort: str = "default",
        include_off_shelf: bool = False,
        store_id: str | None = None,
        shelf_status: ShelfStatus | None = None,
    ) -> list[Dish]:
        """顾客端检索。默认只返回已上架菜品。"""
        clauses: list[str] = []
        params: list[object] = []
        if shelf_status is not None:
            clauses.append("d.shelf_status = ?")
            params.append(shelf_status.value)
        elif not include_off_shelf:
            clauses.append("d.shelf_status = ?")
            params.append(ShelfStatus.ON_SHELF.value)
        if store_id:
            clauses.append("d.store_id = ?")
            params.append(store_id)
        if keyword:
            clauses.append("(d.name LIKE ? OR s.name LIKE ? OR c.name LIKE ?)")
            like = f"%{keyword}%"
            params.extend([like, like, like])
        if category_id:
            clauses.append("d.category_id = ?")
            params.append(category_id)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        order_by = {
            "price_asc": "d.price_cents ASC, d.sales DESC",
            "price_desc": "d.price_cents DESC, d.sales DESC",
            "sales": "d.sales DESC, d.name",
            "default": "s.sales DESC, c.sort_order, d.sales DESC",
        }.get(sort, "s.sales DESC, c.sort_order, d.sales DESC")
        rows = self.db.query_all(f"{_DISH_SELECT} {where} ORDER BY {order_by}", params)
        return [row_to_dish(row) for row in rows]

    def list_by_store(
        self,
        store_id: str,
        keyword: str = "",
        category_id: str | None = None,
        shelf_status: ShelfStatus | None = None,
    ) -> list[Dish]:
        clauses = ["d.store_id = ?"]
        params: list[object] = [store_id]
        if keyword:
            clauses.append("(d.name LIKE ? OR c.name LIKE ?)")
            like = f"%{keyword}%"
            params.extend([like, like])
        if category_id:
            clauses.append("d.category_id = ?")
            params.append(category_id)
        if shelf_status is not None:
            clauses.append("d.shelf_status = ?")
            params.append(shelf_status.value)
        rows = self.db.query_all(
            f"{_DISH_SELECT} WHERE {' AND '.join(clauses)} ORDER BY c.sort_order, d.name",
            params,
        )
        return [row_to_dish(row) for row in rows]

    def add(self, dish: Dish) -> None:
        self.db.execute(
            """
            INSERT INTO dishes(dish_id, store_id, category_id, name, price_cents,
                               stock, sold_out, shelf_status, sales, description, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                dish.dish_id,
                dish.store_id,
                dish.category_id,
                dish.name,
                dish.price.cents,
                dish.stock,
                int(dish.sold_out),
                dish.shelf_status.value,
                dish.sales,
                dish.description,
                datetime_text(dish.updated_at),
            ),
        )

    def update(self, dish: Dish) -> None:
        self.db.execute(
            """
            UPDATE dishes
            SET category_id = ?, name = ?, price_cents = ?, stock = ?,
                sold_out = ?, shelf_status = ?, description = ?, updated_at = ?
            WHERE dish_id = ? AND store_id = ?
            """,
            (
                dish.category_id,
                dish.name,
                dish.price.cents,
                dish.stock,
                int(dish.sold_out),
                dish.shelf_status.value,
                dish.description,
                datetime_text(dish.updated_at),
                dish.dish_id,
                dish.store_id,
            ),
        )

    def delete(self, dish_id: str, store_id: str) -> None:
        """删除菜品，并清理购物车中的对应条目；历史订单保留菜品快照。"""
        with self.db.transaction():
            self.db.execute("DELETE FROM cart_items WHERE dish_id = ?", (dish_id,))
            self.db.execute(
                "DELETE FROM dishes WHERE dish_id = ? AND store_id = ?",
                (dish_id, store_id),
            )

    def set_shelf_status(self, dish_id: str, status: ShelfStatus) -> None:
        self.db.execute(
            "UPDATE dishes SET shelf_status = ?, updated_at = ? WHERE dish_id = ?",
            (status.value, datetime_text(now()), dish_id),
        )

    def set_sold_out(self, dish_id: str, sold_out: bool) -> None:
        self.db.execute(
            "UPDATE dishes SET sold_out = ?, updated_at = ? WHERE dish_id = ?",
            (int(sold_out), datetime_text(now()), dish_id),
        )

    def set_stock(self, dish_id: str, stock: int) -> None:
        sold_out = 1 if stock <= 0 else 0
        self.db.execute(
            "UPDATE dishes SET stock = ?, sold_out = ?, updated_at = ? WHERE dish_id = ?",
            (stock, sold_out, datetime_text(now()), dish_id),
        )

    def decrement_stock(self, dish_id: str, quantity: int) -> bool:
        """原子扣减库存；库存不足时返回 False。"""
        cursor = self.db.execute(
            """
            UPDATE dishes
            SET stock = stock - ?,
                sold_out = CASE WHEN stock - ? <= 0 THEN 1 ELSE sold_out END,
                updated_at = ?
            WHERE dish_id = ? AND stock >= ?
            """,
            (quantity, quantity, datetime_text(now()), dish_id, quantity),
        )
        return cursor.rowcount == 1

    def restore_stock(self, dish_id: str, quantity: int) -> None:
        """取消订单时回补库存。"""
        self.db.execute(
            """
            UPDATE dishes
            SET stock = stock + ?,
                sold_out = CASE WHEN stock + ? > 0 THEN 0 ELSE sold_out END,
                updated_at = ?
            WHERE dish_id = ?
            """,
            (quantity, quantity, datetime_text(now()), dish_id),
        )

    def increment_sales(self, dish_id: str, quantity: int) -> None:
        self.db.execute(
            "UPDATE dishes SET sales = sales + ? WHERE dish_id = ?",
            (quantity, dish_id),
        )

    def count_by_store(self, store_id: str) -> int:
        return int(
            self.db.scalar("SELECT COUNT(*) FROM dishes WHERE store_id = ?", (store_id,))
            or 0
        )
