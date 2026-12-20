"""Synthetic session lifecycle cases, pending isolated database verification."""
from datetime import timedelta
from types import SimpleNamespace

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from ninja.errors import HttpError

from apps.identity.models import AccessSession, AuditEvent
from apps.student_registry import tests as registry_tests
from apps.tenancy.models import Membership
from .models import Allocation, Assignment, Change, ExamRoom, Invigilator, Room, RoomSession
from .session_lifecycle import AllocationUsabilityError, close_session, open_session, reopen_session


class SessionLifecycleCases(TestCase):
    def setUp(self):
        registry_tests.RegistryTests.setUp(self)
        self.member.role = Membership.Role.EXAM_SUPERVISOR
        self.member.permissions = ["attendance.session.open", "attendance.session.close", "attendance.session.reopen"]
        self.member.save(update_fields=["role", "permissions"])
        user = get_user_model().objects.create_user(username="invigilator-test", password="test-only")
        membership = Membership.objects.create(tenant=self.tenant, user=user, role=Membership.Role.INVIGILATOR)
        invigilator = Invigilator.objects.create(tenant=self.tenant, membership=membership)
        room = Room.objects.create(tenant=self.tenant, code="ROOM1", name="Room", capacity=20)
        self.exam_room = ExamRoom.objects.create(tenant=self.tenant, exam=self.exam, room=room, capacity=20)
        self.assignment = Assignment.objects.create(tenant=self.tenant, exam_room=self.exam_room,
                                                     invigilator=invigilator)

    def test_close_reopen_preserves_first_snapshot_and_history(self):
        session = open_session(self.request, self.exam_room.id)
        closed = close_session(self.request, session.id, session.version, "Synthetic close reason")
        first = dict(closed.closure_snapshot)
        reopened = reopen_session(self.request, closed.id, closed.version, "Synthetic reopen reason")
        closed_again = close_session(self.request, reopened.id, reopened.version, "Synthetic second close")
        self.assertEqual(closed_again.closure_snapshot, first)
        self.assertEqual(Change.objects.filter(object_id=closed.id, kind="session.closed").count(), 2)
        self.assertEqual(Change.objects.filter(object_id=closed.id, kind="session.reopened").count(), 1)
        self.assertTrue(AuditEvent.objects.filter(action="session.reopened").exists())

    def test_reopen_requires_permission_and_fresh_step_up(self):
        session = open_session(self.request, self.exam_room.id)
        session = close_session(self.request, session.id, session.version, "Synthetic close reason")
        self.member.permissions = ["attendance.session.open", "attendance.session.close"]
        self.member.save(update_fields=["permissions"])
        with self.assertRaises(HttpError):
            reopen_session(self.request, session.id, session.version, "Synthetic reopen reason")
        self.member.permissions.append("attendance.session.reopen")
        self.member.save(update_fields=["permissions"])
        self.access.step_up_at = timezone.now() - timedelta(minutes=11)
        self.access.save(update_fields=["step_up_at"])
        with self.assertRaises(HttpError) as caught:
            reopen_session(self.request, session.id, session.version, "Synthetic reopen reason")
        self.assertEqual(caught.exception.status_code, 428)
        self.assertEqual(caught.exception.message, "Recent step-up authentication required")

    def make_allocation(self, student=None, seat=1, allocation_tenant=None):
        from apps.student_registry.models import Eligibility, ExamRegistration
        student = student or self.student
        eligibility = Eligibility.objects.create(tenant=self.tenant, student=student, exam=self.exam,
            subject=self.subject, status="eligible", verified_by=self.user, verified_at=timezone.now(),
            student_version=student.version)
        registration = ExamRegistration.objects.create(tenant=self.tenant, student=student,
            exam=self.exam, subject=self.subject, eligibility=eligibility, status="registered")
        allocation = Allocation.objects.create(tenant=allocation_tenant or self.tenant,
            registration=registration, exam_room=self.exam_room, seat=seat, snapshot={"original": "preserved"})
        return allocation, registration, eligibility

    def closed_session(self):
        session = open_session(self.request, self.exam_room.id)
        return close_session(self.request, session.id, session.version, "Synthetic close reason")

    def assert_reopen_blocked(self, session, expected_issue):
        snapshot = session.closure_snapshot
        version = session.version
        changes = list(Change.objects.filter(object_id=session.id).order_by("id").values())
        with self.assertRaises(AllocationUsabilityError) as caught:
            reopen_session(self.request, session.id, version, "Synthetic reopen reason")
        self.assertIn(expected_issue, caught.exception.issues)
        session.refresh_from_db()
        self.assertEqual(session.status, "closed")
        self.assertEqual(session.version, version)
        self.assertEqual(session.closure_snapshot, snapshot)
        self.assertEqual(list(Change.objects.filter(object_id=session.id).order_by("id").values()), changes)
        self.assertFalse(AuditEvent.objects.filter(action="session.reopened", target_id=str(session.id)).exists())
        return caught.exception.issues

    def test_valid_allocation_reopens_with_original_snapshot(self):
        allocation, _, _ = self.make_allocation()
        session = self.closed_session()
        snapshot = session.closure_snapshot
        reopened = reopen_session(self.request, session.id, session.version, "Synthetic reopen reason")
        self.assertEqual(reopened.status, "open")
        self.assertEqual(reopened.closure_snapshot, snapshot)
        allocation.refresh_from_db()
        self.assertTrue(allocation.active)
        self.assertEqual(allocation.snapshot, {"original": "preserved"})

    def test_withdrawn_and_cancelled_registrations_block_reopening(self):
        allocation, registration, _ = self.make_allocation()
        session = self.closed_session()
        for status in ("withdrawn", "cancelled"):
            with self.subTest(status=status):
                registration.status = status
                registration.save(update_fields=["status"])
                self.assert_reopen_blocked(session, {"allocation_id": str(allocation.id),
                                                     "code": "registration_not_active"})

    def test_ineligible_and_under_review_block_reopening(self):
        allocation, _, eligibility = self.make_allocation()
        session = self.closed_session()
        for status in ("ineligible", "under_review"):
            with self.subTest(status=status):
                eligibility.status = status
                eligibility.save(update_fields=["status"])
                self.assert_reopen_blocked(session, {"allocation_id": str(allocation.id),
                    "code": "registration_or_eligibility_invalid"})

    def test_stale_eligibility_and_invalid_student_subject_block_reopening(self):
        allocation, _, _ = self.make_allocation()
        session = self.closed_session()
        self.student.version += 1
        self.student.save(update_fields=["version"])
        issue = {"allocation_id": str(allocation.id), "code": "registration_or_eligibility_invalid"}
        self.assert_reopen_blocked(session, issue)
        self.student.version -= 1
        self.student.save(update_fields=["version"])
        self.student.is_active = False
        self.student.save(update_fields=["is_active"])
        self.assert_reopen_blocked(session, issue)
        self.student.is_active = True
        self.student.save(update_fields=["is_active"])
        self.subject.is_active = False
        self.subject.save(update_fields=["is_active"])
        self.assert_reopen_blocked(session, issue)

    def test_foreign_allocation_rejected_without_identifier(self):
        allocation, _, _ = self.make_allocation()
        session = self.closed_session()
        allocation.tenant = self.other
        allocation.save(update_fields=["tenant"])
        issues = self.assert_reopen_blocked(session, {"code": "room_allocation_ownership_inconsistent"})
        self.assertNotIn(str(allocation.id), str(issues))
        self.assertNotIn(str(self.other.id), str(issues))

    def test_one_invalid_allocation_blocks_entire_room(self):
        from apps.student_registry.models import Student
        self.make_allocation()
        second = Student.objects.create(tenant=self.tenant, usn="TEST-002", student_name="Second Student",
            academic_year=self.year, programme=self.programme, course=self.course, semester=1)
        invalid, registration, _ = self.make_allocation(student=second, seat=2)
        session = self.closed_session()
        registration.status = "withdrawn"
        registration.save(update_fields=["status"])
        issues = self.assert_reopen_blocked(session, {"allocation_id": str(invalid.id),
                                                       "code": "registration_not_active"})
        self.assertEqual(len(issues), 1)

    def test_inactive_assignment_still_blocks_reopening(self):
        self.make_allocation()
        session = self.closed_session()
        self.assignment.active = False
        self.assignment.save(update_fields=["active"])
        with self.assertRaises(HttpError) as caught:
            reopen_session(self.request, session.id, session.version, "Synthetic reopen reason")
        self.assertEqual(caught.exception.status_code, 422)
        session.refresh_from_db()
        self.assertEqual(session.status, "closed")

    def test_overlapping_session_still_blocks_reopening(self):
        from apps.academic.models import ExamSession
        self.make_allocation()
        session = self.closed_session()
        other_exam = ExamSession.objects.create(tenant=self.tenant, academic_year=self.year,
            programme=self.programme, term=self.term, name="Overlapping exam",
            starts_at=self.exam.starts_at, ends_at=self.exam.ends_at)
        other_room = ExamRoom.objects.create(tenant=self.tenant, exam=other_exam,
            room=self.exam_room.room, capacity=self.exam_room.capacity)
        other_assignment = Assignment.objects.create(tenant=self.tenant, exam_room=other_room,
            invigilator=self.assignment.invigilator)
        RoomSession.objects.create(tenant=self.tenant, exam_room=other_room, assignment=other_assignment,
            opened_by=self.user, opened_at=timezone.now())
        with self.assertRaises(HttpError) as caught:
            reopen_session(self.request, session.id, session.version, "Synthetic reopen reason")
        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(caught.exception.message, "The room has an overlapping open session")
        session.refresh_from_db()
        self.assertEqual(session.status, "closed")
