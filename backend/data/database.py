"""SQLite 连接与事务管理。

``Database`` 只暴露执行 SQL 的最小接口，仓储层负责把行映射为领域对象。
事务支持嵌套：外层使用 ``BEGIN IMMEDIATE``，内层使用 SAVEPOINT，
这样下单、退款、状态回写可以组合在同一个原子操作中。
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Sequence

from backend.data.schema import SCHEMA_SQL


class Database:
    """轻量 SQLite 封装。"""

    def __init__(self, path: str | Path = ":memory:") -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(self.path, check_same_thread=False)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.execute("PRAGMA journal_mode = WAL")
        self._connection.execute("PRAGMA synchronous = NORMAL")
        self._connection.isolation_level = None
        self._depth = 0
        self.initialize()

    @property
    def connection(self) -> sqlite3.Connection:
        """返回底层连接，仅供仓储使用。"""
        return self._connection

    def initialize(self) -> None:
        """创建表与索引，并为旧数据库补齐后加的字段。"""
        self._connection.executescript(SCHEMA_SQL)
        self._ensure_column("stores", "area_name", "TEXT NOT NULL DEFAULT ''")
        self._ensure_column("dishes", "image_url", "TEXT NOT NULL DEFAULT ''")
        self._ensure_column("users", "is_active", "INTEGER NOT NULL DEFAULT 1")

    def _ensure_column(self, table: str, column: str, definition: str) -> None:
        """旧库没有该列时补上，避免升级后无法读写。"""
        columns = {
            row["name"]
            for row in self._connection.execute(f"PRAGMA table_info({table})")
        }
        if column not in columns:
            self._connection.execute(
                f"ALTER TABLE {table} ADD COLUMN {column} {definition}"
            )

    def execute(self, sql: str, params: Sequence[Any] = ()) -> sqlite3.Cursor:
        """执行写语句。"""
        return self._connection.execute(sql, params)

    def executemany(self, sql: str, rows: Sequence[Sequence[Any]]) -> sqlite3.Cursor:
        """批量执行写语句。"""
        return self._connection.executemany(sql, rows)

    def query_all(self, sql: str, params: Sequence[Any] = ()) -> list[sqlite3.Row]:
        """查询多行。"""
        return list(self._connection.execute(sql, params).fetchall())

    def query_one(self, sql: str, params: Sequence[Any] = ()) -> sqlite3.Row | None:
        """查询单行。"""
        return self._connection.execute(sql, params).fetchone()

    def scalar(self, sql: str, params: Sequence[Any] = ()) -> Any:
        """查询单值。"""
        row = self.query_one(sql, params)
        if row is None:
            return None
        return row[0]

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """开启事务；支持嵌套 SAVEPOINT。"""
        if self._depth == 0:
            self._connection.execute("BEGIN IMMEDIATE")
            self._depth = 1
            try:
                yield
            except Exception:
                self._connection.execute("ROLLBACK")
                raise
            else:
                self._connection.execute("COMMIT")
            finally:
                self._depth = 0
        else:
            savepoint = f"sp_{self._depth}"
            self._connection.execute(f"SAVEPOINT {savepoint}")
            self._depth += 1
            try:
                yield
            except Exception:
                self._connection.execute(f"ROLLBACK TO {savepoint}")
                self._connection.execute(f"RELEASE {savepoint}")
                raise
            else:
                self._connection.execute(f"RELEASE {savepoint}")
            finally:
                self._depth -= 1

    def close(self) -> None:
        """关闭连接。"""
        self._connection.close()

    def __enter__(self) -> "Database":
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()
