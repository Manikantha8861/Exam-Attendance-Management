"""Evidence guard cases. Authored only; requires separately authorized isolated database."""
import json
from uuid import uuid4

from django.test import TestCase
from ninja.errors import HttpError

from apps.exam_allocation import allocation_changes
from apps.exam_allocation.models import Allocation, Change, ExamRoom, Room
from apps.student_registry import models as registry
from apps.student_registry import tests as registry_tests
from apps.tenancy.models import Membership


class AllocationEvidenceGuardTests(TestCase):
    def setUp(self):
        registry_tests.RegistryTests.setUp(self)
        self.member.permissions = ["allocations.correct"]
        self.member.role = Membership.Role.EXAM_ADMIN
        self.member.save(update_fields=["permissions", "role"])
        eligibility = registry.Eligibility.objects.create(
            tenant=self.tenant, student=self.student, exam=self.exam, subject=self.subject,
            status="eligible", reason="Synthetic eligibility", verified_by=self.user,
            verified_at=self.access.step_up_at, student_version=self.student.version,
        )
        registration = registry.ExamRegistration.objects.create(
            tenant=self.tenant, student=self.student, exam=self.exam, subject=self.subject,
            eligibility=eligibility, status="registered")
        room = Room.objects.create(tenant=self.tenant, code="GUARD1", name="Guard room", capacity=20)
        self.exam_room = ExamRoom.objects.create(tenant=self.tenant, exam=self.exam, room=room, capacity=20)
        self.allocation = Allocation.objects.create(
            tenant=self.tenant, registration=registration, exam_room=self.exam_room, seat=1)
        self.client.force_login(self.user)
        session = self.client.session
        session["attendance_tenant_id"] = str(self.tenant.id)
        session["attendance_access_session"] = str(self.access.id)
        session.save()

    def body(self, correction):
        body = {"version": self.allocation.version, "reason": "Synthetic correction reason",
                "evidence": "valid-looking-reference", "key": str(uuid4())}
        if correction:
            body.update({"exam_room_id": str(self.exam_room.id), "seat": 2})
        return body

    def test_both_api_operations_are_denied_without_mutation(self):
        before = Change.objects.filter(object_id=self.allocation.id).count()
        for action in ("correct", "cancel"):
            with self.subTest(action=action):
                response = self.client.post(
                    f"/api/v1/allocation/allocations/{self.allocation.id}/{action}",
                    data=json.dumps(self.body(action == "correct")), content_type="application/json")
                self.assertEqual(response.status_code, 503)
                self.allocation.refresh_from_db()
                self.assertTrue(self.allocation.active)
                self.assertEqual(self.allocation.seat, 1)
                self.assertEqual(Change.objects.filter(object_id=self.allocation.id).count(), before)

    def test_direct_service_operations_reject_reference(self):
        before = Change.objects.filter(object_id=self.allocation.id).count()
        for correction in (False, True):
            with self.subTest(correction=correction):
                params = {"version": self.allocation.version, "reason": "Synthetic correction reason",
                          "evidence": "valid-looking-reference", "key": uuid4()}
                if correction:
                    params.update({"exam_room_id": self.exam_room.id, "seat": 2})
                with self.assertRaises(HttpError) as caught:
                    allocation_changes.change(self.request, self.allocation.id, **params)
                self.assertEqual(caught.exception.status_code, 503)
                self.allocation.refresh_from_db()
                self.assertTrue(self.allocation.active)
                self.assertEqual(Change.objects.filter(object_id=self.allocation.id).count(), before)

    def test_permission_and_tenant_rejections_remain(self):
        self.member.permissions = []
        self.member.save(update_fields=["permissions"])
        response = self.client.post(
            f"/api/v1/allocation/allocations/{self.allocation.id}/cancel",
            data=json.dumps(self.body(False)), content_type="application/json")
        self.assertEqual(response.status_code, 403)
        self.member.permissions = ["allocations.correct"]
        self.member.save(update_fields=["permissions"])
        self.request.headers["X-Tenant-Id"] = str(uuid4())
        with self.assertRaises(HttpError) as caught:
            allocation_changes.change(self.request, self.allocation.id, version=1,
                reason="Synthetic correction reason", evidence="valid-looking-reference", key=uuid4())
        self.assertEqual(caught.exception.status_code, 403)
        self.assertEqual(caught.exception.message, "Conflicting tenant context")

    def test_unrelated_room_creation_path_does_not_invoke_guard(self):
        from unittest.mock import patch
        from apps.exam_allocation.management import room_create
        self.member.permissions = ["rooms.write"]
        self.member.save(update_fields=["permissions"])
        with patch("apps.exam_allocation.allocation_changes._prepare",
                   side_effect=AssertionError("Allocation guard called unexpectedly")):
            room = room_create(self.request, "OTHER-ROOM", "Other room", 10)
        self.assertEqual(room.code, "OTHER-ROOM")

    def test_capabilities_never_advertise_allocation_changes(self):
        for role in (Membership.Role.EXAM_ADMIN, Membership.Role.EXAM_SUPERVISOR,
                     Membership.Role.CORRECTION_OFFICER, Membership.Role.INVIGILATOR):
            with self.subTest(role=role):
                self.member.role = role
                self.member.permissions = ["allocations.correct", "allocations.correct.closed",
                    "invigilators.assign", "attendance.force_invigilator_assignment"]
                self.member.save(update_fields=["role", "permissions"])
                response = self.client.get("/api/v1/allocation/capabilities",
                                           {"exam_room_id": str(self.exam_room.id)})
                self.assertEqual(response.status_code, 200)
                self.assertIs(response.json()["allocation_change"], False)

    def test_capabilities_reject_other_tenant_room(self):
        response = self.client.get("/api/v1/allocation/capabilities",
            {"exam_room_id": str(self.exam_room.id)}, HTTP_X_TENANT_ID=str(self.other.id))
        self.assertEqual(response.status_code, 403)

    def test_allocation_preview_and_confirmation_remain_available(self):
        from apps.exam_allocation.models import Assignment, Invigilator
        from django.contrib.auth import get_user_model
        self.allocation.active = False
        self.allocation.save(update_fields=["active"])
        invigilator_user = get_user_model().objects.create_user(username="preview-invigilator", password="test-only")
        invigilator_member = Membership.objects.create(tenant=self.tenant, user=invigilator_user,
                                                      role=Membership.Role.INVIGILATOR)
        profile = Invigilator.objects.create(tenant=self.tenant, membership=invigilator_member)
        Assignment.objects.create(tenant=self.tenant, exam_room=self.exam_room, invigilator=profile)
        self.member.permissions = ["allocations.read", "allocations.write"]
        self.member.save(update_fields=["permissions"])
        rows = [{"registration_id": str(self.allocation.registration_id),
                 "exam_room_id": str(self.exam_room.id), "seat": 1}]
        preview = self.client.post("/api/v1/allocation/allocations/preview",
                                   data=json.dumps({"rows": rows}), content_type="application/json")
        self.assertEqual(preview.status_code, 200)
        self.assertTrue(preview.json()["valid"])
        response = self.client.post("/api/v1/allocation/allocations/commit",
            data=json.dumps({"rows": rows, "key": str(uuid4()), "token": preview.json()["token"]}),
            content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["created"], 1)
