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


class AdminRequestTest(ServiceTestCase):
    def test_admin_account_requires_another_admin(self) -> None:
        request = self.container.registration.request_admin_account(
            self.admin,
            "admin3",
            "secret1",
            "新管理员",
            "13800000094",
        )
        self.assertEqual(request.role, UserRole.ADMIN)
        self.assertIsNone(self.container.users.get_by_account("admin3"))
        with self.assertRaises(PermissionDeniedError):
            self.container.registration.approve_request(
                self.admin, request.request_id
            )
        user = self.container.registration.approve_request(
            self.admin2, request.request_id
        )
        self.assertEqual(user.role, UserRole.ADMIN)
        login = self.container.auth.login("admin3", "secret1", UserRole.ADMIN)
        self.assertEqual(login.user_id, user.user_id)
        created = self.container.account_requests.get(request.request_id)
        self.assertEqual(created.reviewed_by, self.admin2.user_id)

    def test_only_admin_can_request_admin_account(self) -> None:
        with self.assertRaises(PermissionDeniedError):
            self.container.registration.request_admin_account(
                self.customer,
                "admin3",
                "secret1",
                "新管理员",
                "13800000094",
            )
        with self.assertRaises(PermissionDeniedError):
            self.container.registration.request_admin_account(
                self.merchant,
                "admin3",
                "secret1",
                "新管理员",
                "13800000094",
            )
        with self.assertRaises(PermissionDeniedError):
            self.container.registration.list_requests(self.customer)

    def test_pending_admin_request_blocks_duplicate(self) -> None:
        self.container.registration.request_admin_account(
            self.admin, "admin3", "secret1", "新管理员", "13800000094"
        )
        with self.assertRaises(ValidationError):
            self.container.registration.request_admin_account(
                self.admin2, "admin3", "secret1", "新管理员", "13800000095"
            )

    def test_public_application_still_needs_admin_approval(self) -> None:
        request = self.container.registration.apply_account(
            "new_shop", "secret1", "新店主", "13800000097", UserRole.MERCHANT
        )
        with self.assertRaises(PermissionDeniedError):
            self.container.registration.approve_request(
                self.merchant, request.request_id
            )
        user = self.container.registration.approve_request(
            self.admin, request.request_id
        )
        self.assertEqual(user.role, UserRole.MERCHANT)
        store = self.container.catalog.merchant_store(user.user_id)
        self.assertTrue(self.container.catalog.list_categories(store.store_id))


if __name__ == "__main__":
    unittest.main()
