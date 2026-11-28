"""仓储、事务与演示数据测试。"""

from __future__ import annotations

import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.data.database import Database
from backend.data.seed import seed_demo_data
from backend.services.container import ServiceContainer
from shared.domain.enums import UserRole
from shared.domain.exceptions import PermissionDeniedError, ValidationError


class DatabaseTransactionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = TemporaryDirectory()
        self.db = Database(Path(self.temp_dir.name) / "nested" / "tx.db")

    def tearDown(self) -> None:
        self.db.close()
        self.temp_dir.cleanup()

    def test_schema_initialized(self) -> None:
        tables = {
            row["name"]
            for row in self.db.query_all(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        for table in (
            "users",
            "addresses",
            "stores",
            "dishes",
            "carts",
            "cart_items",
            "orders",
            "order_items",
            "payments",
            "refunds",
            "delivery_tasks",
            "operation_logs",
            "notifications",
        ):
            self.assertIn(table, tables)

    def test_rollback_on_error(self) -> None:
        with self.assertRaises(RuntimeError):
            with self.db.transaction():
                self.db.execute(
                    "INSERT INTO users(user_id, account, name, phone, role, password_hash, created_at)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?)",
                    ("u1", "a1", "A", "130", "顾客", "x", "2026-01-01T00:00:00"),
                )
                raise RuntimeError("boom")
        self.assertEqual(self.db.scalar("SELECT COUNT(*) FROM users"), 0)

    def test_nested_savepoint_rolls_back_inner_only(self) -> None:
        with self.db.transaction():
            self.db.execute(
                "INSERT INTO users(user_id, account, name, phone, role, password_hash, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                ("u1", "a1", "A", "130", "顾客", "x", "2026-01-01T00:00:00"),
            )
            with self.assertRaises(RuntimeError):
                with self.db.transaction():
                    self.db.execute(
                        "INSERT INTO users(user_id, account, name, phone, role, password_hash, created_at)"
                        " VALUES (?, ?, ?, ?, ?, ?, ?)",
                        ("u2", "a2", "B", "131", "顾客", "x", "2026-01-01T00:00:00"),
                    )
                    raise RuntimeError("inner boom")
            self.db.execute(
                "INSERT INTO users(user_id, account, name, phone, role, password_hash, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                ("u3", "a3", "C", "132", "顾客", "x", "2026-01-01T00:00:00"),
            )
        rows = self.db.query_all("SELECT user_id FROM users ORDER BY user_id")
        self.assertEqual([row["user_id"] for row in rows], ["u1", "u3"])

    def test_duplicate_account_aborts_whole_transaction(self) -> None:
        with self.assertRaises(sqlite3.IntegrityError):
            with self.db.transaction():
                self.db.execute(
                    "INSERT INTO users(user_id, account, name, phone, role, password_hash, created_at)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?)",
                    ("u1", "same", "A", "130", "顾客", "x", "2026-01-01T00:00:00"),
                )
                self.db.execute(
                    "INSERT INTO users(user_id, account, name, phone, role, password_hash, created_at)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?)",
                    ("u2", "same", "B", "131", "顾客", "x", "2026-01-01T00:00:00"),
                )
        self.assertEqual(self.db.scalar("SELECT COUNT(*) FROM users"), 0)
        # 回滚后事务深度已复位，可以继续使用
        with self.db.transaction():
            self.db.execute(
                "INSERT INTO users(user_id, account, name, phone, role, password_hash, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                ("u3", "new", "C", "132", "顾客", "x", "2026-01-01T00:00:00"),
            )
        self.assertEqual(self.db.scalar("SELECT COUNT(*) FROM users"), 1)


class SeedDataTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "seed.db"

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_seed_counts_and_login(self) -> None:
        container = ServiceContainer.create(self.db_path, seed=True)
        try:
            self.assertEqual(container.db.scalar("SELECT COUNT(*) FROM users"), 10)
            self.assertEqual(container.db.scalar("SELECT COUNT(*) FROM stores"), 5)
            self.assertEqual(container.db.scalar("SELECT COUNT(*) FROM dishes"), 20)
            self.assertEqual(container.db.scalar("SELECT COUNT(*) FROM orders"), 16)
            user = container.auth.login("customer1", "123456", UserRole.CUSTOMER)
            self.assertEqual(user.name, "张伟")
            with self.assertRaises(ValidationError):
                container.auth.login("customer1", "wrong", UserRole.CUSTOMER)
            with self.assertRaises(PermissionDeniedError):
                container.auth.login("customer1", "123456", UserRole.MERCHANT)
        finally:
            container.close()

    def test_seed_is_idempotent_without_force(self) -> None:
        db = Database(self.db_path)
        try:
            seed_demo_data(db)
            first = db.scalar("SELECT COUNT(*) FROM users")
            seed_demo_data(db)
            self.assertEqual(db.scalar("SELECT COUNT(*) FROM users"), first)
            self.assertEqual(db.scalar("SELECT COUNT(*) FROM dishes"), 20)
        finally:
            db.close()

    def test_seed_force_resets_modified_data(self) -> None:
        db = Database(self.db_path)
        try:
            seed_demo_data(db)
            db.execute("UPDATE stores SET name = '被修改的店名' WHERE store_id = 's1'")
            db.execute(
                "INSERT INTO users(user_id, account, name, phone, role, password_hash, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                ("u_extra", "extra", "额外用户", "130", "顾客", "x", "2026-01-01T00:00:00"),
            )
            seed_demo_data(db, force=True)
            self.assertEqual(
                db.scalar("SELECT name FROM stores WHERE store_id = 's1'"),
                "川味小馆（建国路店）",
            )
            self.assertIsNone(
                db.scalar("SELECT user_id FROM users WHERE user_id = 'u_extra'")
            )
            self.assertEqual(db.scalar("SELECT COUNT(*) FROM users"), 10)
        finally:
            db.close()

    def test_database_creates_parent_directory(self) -> None:
        nested = Path(self.temp_dir.name) / "a" / "b" / "app.db"
        db = Database(nested)
        try:
            self.assertTrue(nested.exists())
            self.assertIsNotNone(db.scalar("SELECT name FROM sqlite_master LIMIT 1"))
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
