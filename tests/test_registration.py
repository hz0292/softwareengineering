"""注册、入驻申请与管理员审批测试。"""

from __future__ import annotations

import unittest

from shared.domain.enums import AccountRequestStatus, UserRole
from shared.domain.exceptions import PermissionDeniedError, ValidationError
from shared.domain.security import verify_password
from tests.base import ServiceTestCase


class CustomerRegistrationTest(ServiceTestCase):
    def test_register_and_login(self) -> None:
        user = self.container.registration.register_customer(
            "new_guest", "secret1", "新顾客", "13800000099"
        )
        self.assertEqual(user.role, UserRole.CUSTOMER)
        self.assertEqual(user.account, "new_guest")
        self.assertTrue(verify_password("secret1", user.password_hash))
        login = self.container.auth.login("new_guest", "secret1", UserRole.CUSTOMER)
        self.assertEqual(login.user_id, user.user_id)

    def test_account_is_normalized_to_lowercase(self) -> None:
        user = self.container.registration.register_customer(
            "  New_Guest  ", "secret1", "新顾客", "13800000099"
        )
        self.assertEqual(user.account, "new_guest")

    def test_register_validation(self) -> None:
        with self.assertRaises(ValidationError):
            self.container.registration.register_customer(
                "ab", "secret1", "新顾客", "13800000099"
            )
        with self.assertRaises(ValidationError):
            self.container.registration.register_customer(
                "new_guest", "123", "新顾客", "13800000099"
            )
        with self.assertRaises(ValidationError):
            self.container.registration.register_customer(
                "new_guest", "secret1", "  ", "13800000099"
            )
        with self.assertRaises(ValidationError):
            self.container.registration.register_customer(
                "new_guest", "secret1", "新顾客", "12345"
            )

    def test_duplicate_account_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            self.container.registration.register_customer(
                "customer1", "secret1", "重复账号", "13800000099"
            )


class PublicApplicationTest(ServiceTestCase):
    def test_merchant_application_waits_for_approval(self) -> None:
        request = self.container.registration.apply_account(
            "new_shop", "secret1", "新店主", "13800000097", UserRole.MERCHANT
        )
        self.assertEqual(request.status, AccountRequestStatus.PENDING)
        self.assertIsNone(self.container.users.get_by_account("new_shop"))

        user = self.container.registration.approve_request(
            self.admin, request.request_id
        )
        self.assertEqual(user.role, UserRole.MERCHANT)
        store = self.container.catalog.merchant_store(user.user_id)
        self.assertEqual(store.merchant_id, user.user_id)
        self.assertTrue(self.container.catalog.list_categories(store.store_id))
        approved = self.container.account_requests.get(request.request_id)
        self.assertEqual(approved.status, AccountRequestStatus.APPROVED)
        self.assertEqual(approved.reviewed_by, self.admin.user_id)

    def test_courier_application_and_reject(self) -> None:
        request = self.container.registration.apply_account(
            "new_courier", "secret1", "新骑手", "13800000096", UserRole.COURIER
        )
        rejected = self.container.registration.reject_request(
            self.admin, request.request_id, "资料不完整"
        )
        self.assertEqual(rejected.status, AccountRequestStatus.REJECTED)
        self.assertEqual(rejected.review_note, "资料不完整")
        self.assertIsNone(self.container.users.get_by_account("new_courier"))
        with self.assertRaises(ValidationError):
            self.container.registration.approve_request(
                self.admin, request.request_id
            )

    def test_public_apply_rejects_privileged_roles(self) -> None:
        for role in (UserRole.CUSTOMER, UserRole.ADMIN):
            with self.assertRaises(ValidationError):
                self.container.registration.apply_account(
                    "someone", "secret1", "申请人", "13800000095", role
                )

    def test_pending_application_blocks_duplicate(self) -> None:
        self.container.registration.apply_account(
            "new_shop", "secret1", "新店主", "13800000097", UserRole.MERCHANT
        )
        with self.assertRaises(ValidationError):
            self.container.registration.apply_account(
                "new_shop", "secret1", "新店主", "13800000097", UserRole.MERCHANT
            )
        with self.assertRaises(ValidationError):
            self.container.registration.register_customer(
                "new_shop", "secret1", "新店主", "13800000097"
            )


class AdminApprovalTest(ServiceTestCase):
    def test_admin_request_requires_another_admin(self) -> None:
        request = self.container.registration.request_account(
            self.admin,
            "admin3",
            "secret1",
            "新管理员",
            "13800000094",
            UserRole.ADMIN,
        )
        with self.assertRaises(PermissionDeniedError):
            self.container.registration.approve_request(
                self.admin, request.request_id
            )
        user = self.container.registration.approve_request(
            self.admin2, request.request_id
        )
        self.assertEqual(user.role, UserRole.ADMIN)
        created = self.container.account_requests.get(request.request_id)
        self.assertEqual(created.reviewed_by, self.admin2.user_id)

    def test_admin_can_create_courier_after_approval(self) -> None:
        request = self.container.registration.request_account(
            self.admin,
            "courier9",
            "secret1",
            "新骑手",
            "13800000093",
            UserRole.COURIER,
        )
        user = self.container.registration.approve_request(
            self.admin2, request.request_id
        )
        self.assertEqual(user.role, UserRole.COURIER)
        login = self.container.auth.login("courier9", "secret1", UserRole.COURIER)
        self.assertEqual(login.user_id, user.user_id)

    def test_only_admin_can_manage_requests(self) -> None:
        request = self.container.registration.apply_account(
            "new_shop", "secret1", "新店主", "13800000097", UserRole.MERCHANT
        )
        with self.assertRaises(PermissionDeniedError):
            self.container.registration.list_requests(self.customer)
        with self.assertRaises(PermissionDeniedError):
            self.container.registration.approve_request(
                self.merchant, request.request_id
            )
        with self.assertRaises(PermissionDeniedError):
            self.container.registration.request_account(
                self.merchant,
                "x_user",
                "secret1",
                "x",
                "13800000092",
                UserRole.CUSTOMER,
            )

    def test_approved_request_cannot_be_processed_again(self) -> None:
        request = self.container.registration.apply_account(
            "new_shop", "secret1", "新店主", "13800000097", UserRole.MERCHANT
        )
        self.container.registration.approve_request(self.admin, request.request_id)
        with self.assertRaises(ValidationError):
            self.container.registration.approve_request(
                self.admin2, request.request_id
            )
        with self.assertRaises(ValidationError):
            self.container.registration.reject_request(
                self.admin2, request.request_id, "重复处理"
            )

    def test_reject_requires_reason(self) -> None:
        request = self.container.registration.apply_account(
            "new_shop", "secret1", "新店主", "13800000097", UserRole.MERCHANT
        )
        with self.assertRaises(ValidationError):
            self.container.registration.reject_request(
                self.admin, request.request_id, "   "
            )


if __name__ == "__main__":
    unittest.main()
