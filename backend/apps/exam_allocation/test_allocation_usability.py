"""Stage 5 P0 regression cases; require separately authorized isolated verification."""
from django.contrib.auth import get_user_model
from django.test import TestCase
from ninja.errors import HttpError

from apps.student_registry import registrations, students
from apps.tenancy.models import Membership
from .models import Allocation, Assignment, Change, ExamRoom, Invigilator, Room, RoomSession
from .session_lifecycle import AllocationUsabilityError, open_session
from apps.student_registry.tests import RegistryTests


class AllocationUsabilityCases(TestCase):
    def setUp(self):
        RegistryTests.setUp(self)
        user = get_user_model().objects.create_user(username="allocation-invigilator", password="test-only")
        membership = Membership.objects.create(tenant=self.tenant, user=user, role=Membership.Role.INVIGILATOR)
        invigilator = Invigilator.objects.create(tenant=self.tenant, membership=membership)
        room = Room.objects.create(tenant=self.tenant, code="ROOM1", name="Room", capacity=20)
        self.exam_room = ExamRoom.objects.create(tenant=self.tenant, exam=self.exam, room=room, capacity=20)
        self.assignment = Assignment.objects.create(tenant=self.tenant, exam_room=self.exam_room, invigilator=invigilator)
        self.member.role = Membership.Role.EXAM_ADMIN
        self.member.permissions = ["registrations.eligibility", "registrations.write", "students.correct"]
        self.member.save(update_fields=["role", "permissions"])
        self.eligibility = registrations.set_eligibility(self.request, self.student.id, self.exam.id, self.subject.id,
            "eligible", "Verified test eligibility")
        self.registration = registrations.create_registration(
            self.request, self.student.id, self.exam.id, self.subject.id)
        self.allocation = Allocation.objects.create(tenant=self.tenant, registration=self.registration,
            exam_room=self.exam_room, seat=1, snapshot={"original": "preserved"})
        self.member.role = Membership.Role.EXAM_SUPERVISOR
        self.member.permissions = ["attendance.session.open", "attendance.session.close", "attendance.session.reopen"]
        self.member.save(update_fields=["role", "permissions"])

    def assert_blocked_unchanged(self, code):
        history = Change.objects.count()
        snapshot = dict(self.allocation.snapshot)
        with self.assertRaises(AllocationUsabilityError) as caught:
            open_session(self.request, self.exam_room.id)
        self.assertIn({"allocation_id": str(self.allocation.id), "code": code}, caught.exception.issues)
        self.allocation.refresh_from_db()
        self.assertTrue(self.allocation.active)
        self.assertEqual(self.allocation.snapshot, snapshot)
        self.assertEqual(Change.objects.count(), history)
        self.assertFalse(RoomSession.objects.filter(exam_room=self.exam_room).exists())

    def test_valid_allocation_opens(self):
        self.assertEqual(open_session(self.request, self.exam_room.id).status, "open")

    def test_withdrawn_and_cancelled_block(self):
        for status in ("withdrawn", "cancelled"):
            with self.subTest(status=status):
                self.registration.status = status
                self.registration.save(update_fields=["status"])
                self.assert_blocked_unchanged("registration_not_active")

    def test_ineligible_and_under_review_block(self):
        for status in ("ineligible", "under_review"):
            with self.subTest(status=status):
                self.eligibility.status = status
                self.eligibility.save(update_fields=["status"])
                self.assert_blocked_unchanged("registration_or_eligibility_invalid")

    def test_student_correction_stales_eligibility(self):
        self.member.role = Membership.Role.EXAM_ADMIN
        self.member.permissions = ["students.correct"]
        self.member.save(update_fields=["role", "permissions"])
        students.correct_student(self.request, self.student.id, {"student_name": "Corrected"},
                                 self.student.version, "Correct student name")
        self.member.role = Membership.Role.EXAM_SUPERVISOR
        self.member.permissions = ["attendance.session.open"]
        self.member.save(update_fields=["role", "permissions"])
        self.assert_blocked_unchanged("registration_or_eligibility_invalid")

    def test_inactive_subject_blocks(self):
        self.subject.is_active = False
        self.subject.save(update_fields=["is_active"])
        self.assert_blocked_unchanged("registration_or_eligibility_invalid")

    def test_foreign_registration_data_is_not_exposed(self):
        self.registration.tenant = self.other
        self.registration.save(update_fields=["tenant"])
        self.assert_blocked_unchanged("registration_scope_invalid")

    def test_active_lookup_handles_models_and_tenant(self):
        for model, obj in ((ExamRoom, self.exam_room), (Invigilator, self.assignment.invigilator),
                           (Room, self.exam_room.room), (type(self.student), self.student)):
            with self.subTest(model=model.__name__):
                self.assertEqual(students.owned(model, self.tenant.id, obj.id, "record", active=True).id, obj.id)
                with self.assertRaises(HttpError):
                    students.owned(model, self.other.id, obj.id, "record", active=True)
                field = "is_active" if hasattr(obj, "is_active") else "active"
                setattr(obj, field, False)
                obj.save(update_fields=[field])
                with self.assertRaises(HttpError):
                    students.owned(model, self.tenant.id, obj.id, "record", active=True)