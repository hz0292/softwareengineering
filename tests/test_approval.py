"""资料变更审核流程测试。"""

from __future__ import annotations

from shared.domain.enums import (
    ProfileChangeStatus,
    ProfileChangeTarget,
)
from shared.domain.exceptions import (
    PermissionDeniedError,
    ValidationError,
)
from tests.base import ServiceTestCase


class StoreProfileChangeTest(ServiceTestCase):
    """商家修改店铺档案必须经过管理员审核。"""

    def _payload(self, **overrides: object) -> dict[str, object]:
        payload: dict[str, object] = {
            "store_id": "s1",
            "name": "川味小馆（建国路新店）",
            "business_hours": "10:00-23:00",
            "contact": "010-99990000",
            "address": "海淀区中关村大街 9 号",
            "region_code": "海淀区",
            "area_name": "中关村片区",
            "longitude": 116.316,
            "latitude": 39.983,
            "description": "搬迁后的新店。",
        }
        payload.update(overrides)
        return payload

    def _submit(self, **overrides: object):
        payload = self._payload(**overrides)
        return self.container.approval.submit_store_change(self.merchant, **payload)

    def test_store_change_requires_approval(self) -> None:
        request = self._submit()
        self.assertIs(request.status, ProfileChangeStatus.PENDING)
        self.assertIs(request.target_type, ProfileChangeTarget.STORE)

        store = self.container.catalog.get_store("s1")
        self.assertEqual(store.name, "川味小馆（建国路店）")
        self.assertEqual(store.region_code, "朝阳区")
        self.assertEqual(self.container.ranges.list_by_store("s1")[0].area_name, "建国路片区")

        pending = self.container.approval.list_requests(
            self.admin, ProfileChangeStatus.PENDING
        )
        self.assertEqual([item.request_id for item in pending], [request.request_id])

        approved = self.container.approval.approve_request(
            self.admin, request.request_id
        )
        self.assertIs(approved.status, ProfileChangeStatus.APPROVED)

        store = self.container.catalog.get_store("s1")
        self.assertEqual(store.name, "川味小馆（建国路新店）")
        self.assertEqual(store.region_code, "海淀区")
        self.assertEqual(store.area_name, "中关村片区")
        self.assertEqual(store.description, "搬迁后的新店。")

        ranges = self.container.ranges.list_by_store("s1")
        self.assertEqual(len(ranges), 1)
        self.assertEqual(ranges[0].region_code, "海淀区")
        self.assertEqual(ranges[0].area_name, "中关村片区")
        self.assertEqual(ranges[0].max_distance_km, 5.0)

    def test_store_change_only_owner(self) -> None:
        with self.assertRaises(PermissionDeniedError):
            self.container.approval.submit_store_change(
                self.merchant2, "s1", "x", "", "", "海淀区某路", "海淀区", "某片区", 0, 0, ""
            )

    def test_store_change_validation(self) -> None:
        with self.assertRaises(ValidationError):
            self._submit(name="")
        with self.assertRaises(ValidationError):
            self._submit(area_name="")
        with self.assertRaises(ValidationError):
            self._submit(address="")

    def test_store_change_requires_real_difference(self) -> None:
        store = self.container.catalog.get_store("s1")
        with self.assertRaises(ValidationError):
            self.container.approval.submit_store_change(
                self.merchant,
                "s1",
                store.name,
                store.business_hours,
                store.contact,
                store.address,
                store.region_code,
                store.area_name,
                store.longitude,
                store.latitude,
                store.description,
            )

    def test_resubmit_replaces_pending_request(self) -> None:
        first = self._submit()
        second = self._submit(name="第二次提交")
        pending = self.container.approval.list_requests(
            self.admin, ProfileChangeStatus.PENDING
        )
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0].request_id, first.request_id)
        self.assertEqual(pending[0].payload["name"], "第二次提交")
        self.assertEqual(second.request_id, first.request_id)

    def test_reject_keeps_original_profile(self) -> None:
        request = self._submit()
        rejected = self.container.approval.reject_request(
            self.admin, request.request_id, "证照信息不完整"
        )
        self.assertIs(rejected.status, ProfileChangeStatus.REJECTED)
        self.assertEqual(rejected.review_note, "证照信息不完整")
        self.assertEqual(
            self.container.catalog.get_store("s1").name, "川味小馆（建国路店）"
        )
        self.assertIsNone(
            self.container.approval.store_pending(self.merchant, "s1")
        )

    def test_reject_requires_note(self) -> None:
        request = self._submit()
        with self.assertRaises(ValidationError):
            self.container.approval.reject_request(
                self.admin, request.request_id, "  "
            )

    def test_reviewed_request_cannot_be_approved_twice(self) -> None:
        request = self._submit()
        self.container.approval.approve_request(self.admin, request.request_id)
        with self.assertRaises(ValidationError):
            self.container.approval.approve_request(self.admin, request.request_id)

    def test_store_pending_only_owner(self) -> None:
        self._submit()
        self.assertIsNotNone(
            self.container.approval.store_pending(self.merchant, "s1")
        )
        with self.assertRaises(PermissionDeniedError):
            self.container.approval.store_pending(self.merchant2, "s1")


class CourierProfileChangeTest(ServiceTestCase):
    """骑手修改个人资料同样需要管理员审核。"""

    def test_courier_change_requires_approval(self) -> None:
        request = self.container.approval.submit_courier_change(
            self.courier, "李明明", "13600000099"
        )
        self.assertIs(request.target_type, ProfileChangeTarget.COURIER)
        untouched = self.container.users.get("u_cour")
        self.assertEqual(untouched.name, "李明")
        self.assertEqual(untouched.phone, "13600000021")

        self.container.approval.approve_request(self.admin, request.request_id)
        updated = self.container.users.get("u_cour")
        self.assertEqual(updated.name, "李明明")
        self.assertEqual(updated.phone, "13600000099")

    def test_courier_change_validation(self) -> None:
        with self.assertRaises(ValidationError):
            self.container.approval.submit_courier_change(self.courier, "", "13600000099")
        with self.assertRaises(ValidationError):
            self.container.approval.submit_courier_change(self.courier, "李明", "123")
        with self.assertRaises(ValidationError):
            self.container.approval.submit_courier_change(
                self.courier, "李明", "13600000021"
            )

    def test_only_courier_can_submit(self) -> None:
        with self.assertRaises(PermissionDeniedError):
            self.container.approval.submit_courier_change(
                self.merchant, "王强", "13700000011"
            )

    def test_courier_pending_scope(self) -> None:
        request = self.container.approval.submit_courier_change(
            self.courier, "李明明", "13600000099"
        )
        self.assertEqual(
            self.container.approval.courier_pending(self.courier).request_id,
            request.request_id,
        )
        self.assertIsNone(
            self.container.approval.courier_pending(self.courier2)
        )

    def test_current_profile_reflects_approved_change(self) -> None:
        request = self.container.approval.submit_courier_change(
            self.courier, "李明明", "13600000099"
        )
        self.container.approval.approve_request(self.admin, request.request_id)
        profile = self.container.approval.current_profile(self.courier)
        self.assertEqual(profile.name, "李明明")


class ApprovalPermissionTest(ServiceTestCase):
    """审核接口只对平台管理员开放。"""

    def test_only_admin_can_list_and_review(self) -> None:
        request = self.container.approval.submit_courier_change(
            self.courier, "李明明", "13600000099"
        )
        with self.assertRaises(PermissionDeniedError):
            self.container.approval.list_requests(self.merchant)
        with self.assertRaises(PermissionDeniedError):
            self.container.approval.approve_request(
                self.courier, request.request_id
            )
        with self.assertRaises(PermissionDeniedError):
            self.container.approval.reject_request(
                self.merchant2, request.request_id, "无权限"
            )

    def test_merchant_cannot_read_other_store_pending(self) -> None:
        self.container.approval.submit_store_change(
            self.merchant,
            "s1",
            "新名字",
            "10:00-22:00",
            "010-1",
            "朝阳区建国路 1 号",
            "朝阳区",
            "建国路片区",
            116.4,
            39.9,
            "",
        )
        with self.assertRaises(PermissionDeniedError):
            self.container.approval.store_pending(self.merchant2, "s1")
