"""平台管理员注销与恢复账号的测试。"""

from __future__ import annotations

from shared.domain.enums import UserRole
from shared.domain.exceptions import (
    AuthenticationError,
    PermissionDeniedError,
    ValidationError,
)
from tests.base import ServiceTestCase


class AccountDeactivationTest(ServiceTestCase):
    def test_deactivate_and_reactivate_customer(self) -> None:
        deactivated = self.container.admin.deactivate_user(
            self.admin, self.customer.user_id, "账号存在违规行为"
        )
        self.assertFalse(deactivated.is_active)
        with self.assertRaises(AuthenticationError):
            self.login("customer1", UserRole.CUSTOMER)

        users = self.container.admin.list_users(self.admin)
        target = next(item for item in users if item.user_id == self.customer.user_id)
        self.assertFalse(target.is_active)

        restored = self.container.admin.reactivate_user(
            self.admin, self.customer.user_id
        )
        self.assertTrue(restored.is_active)
        self.assertEqual(
            self.login("customer1", UserRole.CUSTOMER).user_id,
            self.customer.user_id,
        )

    def test_cannot_deactivate_self(self) -> None:
        with self.assertRaises(ValidationError):
            self.container.admin.deactivate_user(
                self.admin, self.admin.user_id, "不小心点错"
            )

    def test_deactivate_requires_reason(self) -> None:
        with self.assertRaises(ValidationError):
            self.container.admin.deactivate_user(
                self.admin, self.customer.user_id, "   "
            )

    def test_cannot_deactivate_twice(self) -> None:
        self.container.admin.deactivate_user(
            self.admin, self.customer.user_id, "违规"
        )
        with self.assertRaises(ValidationError):
            self.container.admin.deactivate_user(
                self.admin, self.customer.user_id, "再次注销"
            )

    def test_last_active_admin_is_protected(self) -> None:
        self.container.admin.deactivate_user(
            self.admin, self.admin2.user_id, "管理员离职"
        )
        with self.assertRaises(ValidationError):
            self.container.admin.deactivate_user(
                self.admin2, self.admin.user_id, "只剩一名管理员"
            )

    def test_reactivate_normal_account_is_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            self.container.admin.reactivate_user(self.admin, self.customer.user_id)

    def test_list_users_filters(self) -> None:
        by_role = self.container.admin.list_users(
            self.admin, "", UserRole.MERCHANT
        )
        self.assertEqual({item.account for item in by_role}, {"merchant1", "merchant2"})
        by_keyword = self.container.admin.list_users(self.admin, "customer1")
        self.assertEqual([item.account for item in by_keyword], ["customer1"])

    def test_only_admin_can_manage_accounts(self) -> None:
        with self.assertRaises(PermissionDeniedError):
            self.container.admin.list_users(self.merchant)
        with self.assertRaises(PermissionDeniedError):
            self.container.admin.deactivate_user(
                self.merchant, self.customer.user_id, "越权"
            )
        with self.assertRaises(PermissionDeniedError):
            self.container.admin.reactivate_user(self.customer, self.customer.user_id)
