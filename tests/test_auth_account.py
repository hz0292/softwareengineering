"""登录、权限与地址服务测试。"""

from __future__ import annotations

import unittest

from shared.domain.enums import UserRole
from shared.domain.exceptions import (
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from tests.base import ServiceTestCase


class AuthServiceTest(ServiceTestCase):
    def test_login_success(self) -> None:
        user = self.container.auth.login("customer1", "123456", UserRole.CUSTOMER)
        self.assertEqual(user.name, "张伟")
        self.assertEqual(user.role, UserRole.CUSTOMER)

    def test_login_wrong_password(self) -> None:
        with self.assertRaises(ValidationError):
            self.container.auth.login("customer1", "bad", UserRole.CUSTOMER)

    def test_login_wrong_role(self) -> None:
        with self.assertRaises(PermissionDeniedError):
            self.container.auth.login("customer1", "123456", UserRole.MERCHANT)

    def test_login_unknown_account(self) -> None:
        with self.assertRaises(ValidationError):
            self.container.auth.login("nobody", "123456", UserRole.CUSTOMER)

    def test_login_empty_input(self) -> None:
        with self.assertRaises(ValidationError):
            self.container.auth.login("", "", UserRole.CUSTOMER)

    def test_change_password(self) -> None:
        self.container.auth.change_password(self.customer, "123456", "654321")
        user = self.container.auth.login("customer1", "654321", UserRole.CUSTOMER)
        self.assertEqual(user.user_id, "u_cust")
        with self.assertRaises(ValidationError):
            self.container.auth.login("customer1", "123456", UserRole.CUSTOMER)

    def test_change_password_wrong_old(self) -> None:
        with self.assertRaises(ValidationError):
            self.container.auth.change_password(self.customer, "wrong", "654321")

    def test_change_password_too_short(self) -> None:
        with self.assertRaises(ValidationError):
            self.container.auth.change_password(self.customer, "123456", "123")

    def test_require_role(self) -> None:
        self.assertEqual(
            self.container.auth.require_role(self.admin, UserRole.ADMIN).user_id,
            "u_admin",
        )
        with self.assertRaises(PermissionDeniedError):
            self.container.auth.require_role(self.customer, UserRole.ADMIN)
        with self.assertRaises(PermissionDeniedError):
            self.container.auth.require_role(None, UserRole.CUSTOMER)

    def test_display_name(self) -> None:
        self.assertEqual(self.customer.display_name, "张*")
        self.assertEqual(self.admin.display_name, "赵*")


class AccountServiceTest(ServiceTestCase):
    def test_list_and_default_address(self) -> None:
        addresses = self.container.account.list_addresses(self.customer.user_id)
        self.assertEqual(len(addresses), 2)
        self.assertEqual(addresses[0].address_id, "a1")
        self.assertTrue(addresses[0].is_default)

    def test_add_update_delete_address(self) -> None:
        address = self.container.account.add_address(
            self.customer.user_id,
            "张伟",
            "13800000001",
            "朝阳区建国路100号",
            "朝阳区",
            116.4,
            39.9,
            False,
        )
        self.assertEqual(address.region_code, "朝阳区")
        updated = self.container.account.update_address(
            self.customer.user_id,
            address.address_id,
            "张三",
            "13800000009",
            "朝阳区建国路101号",
            "朝阳区",
            116.41,
            39.91,
            True,
        )
        self.assertEqual(updated.contact, "张三")
        self.assertTrue(updated.is_default)
        self.container.account.delete_address(self.customer.user_id, address.address_id)
        with self.assertRaises(NotFoundError):
            self.container.account.get(address.address_id, self.customer.user_id)

    def test_set_default(self) -> None:
        self.container.account.set_default(self.customer.user_id, "a2")
        addresses = self.container.account.list_addresses(self.customer.user_id)
        self.assertEqual(addresses[0].address_id, "a2")

    def test_cannot_access_other_customer_address(self) -> None:
        with self.assertRaises(NotFoundError):
            self.container.account.get("a3", self.customer.user_id)
        with self.assertRaises(NotFoundError):
            self.container.account.delete_address(self.customer.user_id, "a3")

    def test_invalid_address_fields(self) -> None:
        with self.assertRaises(ValidationError):
            self.container.account.add_address(
                self.customer.user_id, "", "13800000001", "x", "朝阳区"
            )
        with self.assertRaises(ValidationError):
            self.container.account.add_address(
                self.customer.user_id, "张三", "abc", "x", "朝阳区"
            )
        with self.assertRaises(ValidationError):
            self.container.account.add_address(
                self.customer.user_id, "张三", "13800000001", "", "朝阳区"
            )
        with self.assertRaises(ValidationError):
            self.container.account.add_address(
                self.customer.user_id, "张三", "13800000001", "x", ""
            )
        with self.assertRaises(ValidationError):
            self.container.account.add_address(
                self.customer.user_id,
                "张三",
                "13800000001",
                "x",
                "朝阳区",
                200,
                100,
            )

    def test_address_completeness(self) -> None:
        address = self.container.account.get("a1", self.customer.user_id)
        self.assertTrue(address.is_complete)
        self.assertIn("朝阳区", address.full_text)
        self.assertEqual(address.coordinates, (116.3975, 39.9088))


if __name__ == "__main__":
    unittest.main()
