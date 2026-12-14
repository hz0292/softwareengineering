"""用户与地址仓储。"""

from __future__ import annotations

from backend.data.database import Database
from backend.data.mappers import datetime_text, row_to_address, row_to_user
from backend.data.search import like_pattern
from shared.domain.enums import UserRole
from shared.domain.models import Address, User


class UserRepository:
    """账号查询。"""

    def __init__(self, db: Database) -> None:
        self.db = db

    def get(self, user_id: str) -> User | None:
        row = self.db.query_one("SELECT * FROM users WHERE user_id = ?", (user_id,))
        return row_to_user(row) if row else None

    def get_by_account(self, account: str) -> User | None:
        row = self.db.query_one("SELECT * FROM users WHERE account = ?", (account,))
        return row_to_user(row) if row else None

    def list_by_role(self, role: UserRole) -> list[User]:
        rows = self.db.query_all(
            "SELECT * FROM users WHERE role = ? ORDER BY name", (role.value,)
        )
        return [row_to_user(row) for row in rows]

    def add(self, user: User) -> None:
        self.db.execute(
            """
            INSERT INTO users(user_id, account, name, phone, role, password_hash,
                              created_at, is_active)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user.user_id,
                user.account,
                user.name,
                user.phone,
                user.role.value,
                user.password_hash,
                datetime_text(user.created_at),
                int(user.is_active),
            ),
        )

    def list_users(
        self,
        keyword: str = "",
        role: UserRole | None = None,
    ) -> list[User]:
        """按关键词与角色列出账号，供平台管理员管理。"""
        clauses: list[str] = []
        params: list[object] = []
        if role is not None:
            clauses.append("role = ?")
            params.append(role.value)
        if keyword:
            clauses.append(
                "(account LIKE ? OR name LIKE ? OR phone LIKE ?)"
            )
            like = like_pattern(keyword)
            params.extend([like, like, like])
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self.db.query_all(
            f"SELECT * FROM users {where} ORDER BY role, account", params
        )
        return [row_to_user(row) for row in rows]

    def set_active(self, user_id: str, active: bool) -> None:
        self.db.execute(
            "UPDATE users SET is_active = ? WHERE user_id = ?",
            (int(active), user_id),
        )

    def count_active_admins(self) -> int:
        value = self.db.scalar(
            "SELECT COUNT(*) FROM users WHERE role = ? AND is_active = 1",
            (UserRole.ADMIN.value,),
        )
        return int(value or 0)

    def update_password(self, user_id: str, password_hash: str) -> None:
        self.db.execute(
            "UPDATE users SET password_hash = ? WHERE user_id = ?",
            (password_hash, user_id),
        )

    def update_profile(self, user_id: str, name: str, phone: str) -> None:
        self.db.execute(
            "UPDATE users SET name = ?, phone = ? WHERE user_id = ?",
            (name, phone, user_id),
        )


class AddressRepository:
    """收货地址仓储。"""

    def __init__(self, db: Database) -> None:
        self.db = db

    def get(self, address_id: str) -> Address | None:
        row = self.db.query_one(
            "SELECT * FROM addresses WHERE address_id = ?", (address_id,)
        )
        return row_to_address(row) if row else None

    def list_by_customer(self, customer_id: str) -> list[Address]:
        rows = self.db.query_all(
            """
            SELECT * FROM addresses
            WHERE customer_id = ?
            ORDER BY is_default DESC, address_id
            """,
            (customer_id,),
        )
        return [row_to_address(row) for row in rows]

    def add(self, address: Address) -> None:
        with self.db.transaction():
            if address.is_default:
                self.db.execute(
                    "UPDATE addresses SET is_default = 0 WHERE customer_id = ?",
                    (address.customer_id,),
                )
            self.db.execute(
                """
                INSERT INTO addresses(address_id, customer_id, contact, phone, detail,
                                      region_code, longitude, latitude, is_default)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    address.address_id,
                    address.customer_id,
                    address.contact,
                    address.phone,
                    address.detail,
                    address.region_code,
                    address.longitude,
                    address.latitude,
                    int(address.is_default),
                ),
            )

    def update(self, address: Address) -> None:
        with self.db.transaction():
            if address.is_default:
                self.db.execute(
                    "UPDATE addresses SET is_default = 0 WHERE customer_id = ?",
                    (address.customer_id,),
                )
            self.db.execute(
                """
                UPDATE addresses
                SET contact = ?, phone = ?, detail = ?, region_code = ?,
                    longitude = ?, latitude = ?, is_default = ?
                WHERE address_id = ? AND customer_id = ?
                """,
                (
                    address.contact,
                    address.phone,
                    address.detail,
                    address.region_code,
                    address.longitude,
                    address.latitude,
                    int(address.is_default),
                    address.address_id,
                    address.customer_id,
                ),
            )

    def delete(self, address_id: str, customer_id: str) -> None:
        self.db.execute(
            "DELETE FROM addresses WHERE address_id = ? AND customer_id = ?",
            (address_id, customer_id),
        )

    def set_default(self, address_id: str, customer_id: str) -> None:
        with self.db.transaction():
            self.db.execute(
                "UPDATE addresses SET is_default = 0 WHERE customer_id = ?",
                (customer_id,),
            )
            self.db.execute(
                "UPDATE addresses SET is_default = 1 WHERE address_id = ? AND customer_id = ?",
                (address_id, customer_id),
            )
