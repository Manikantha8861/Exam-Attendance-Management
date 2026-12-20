"""Focused Stage 5 concurrency and HTTP denial checks for a disposable PostgreSQL test DB."""
import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace

from django.contrib.auth import get_user_model
from django.db import close_old_connections
from django.test import Client, TestCase, TransactionTestCase
from django.utils import timezone
from ninja.errors import HttpError

from apps.identity.models import AuditEvent
from apps.student_registry import models as registry
from apps.student_registry import tests as registry_tests
from apps.tenancy.models import Membership
from .models import Allocation, Assignment, Change, Confirmation, ExamRoom, Invigilator, Room, RoomSession
from .session_lifecycle import close_session, open_session, reopen_session
from .services import commit, preview


def room_fixture(case):
    # Reuse fixture construction, without inheriting RegistryTests test methods.
    registry_tests.RegistryTests.setUp(case)
    case.member.role = Membership.Role.EXAM_SUPERVISOR
    case.member.permissions = [
        "attendance.session.open", "attendance.session.close", "attendance.session.reopen"
    ]
    case.member.save(update_fields=["role", "permissions"])
    user = get_user_model().objects.create_user(username="stage5-room-invigilator", password="test-only")
    membership = Membership.objects.create(
        tenant=case.tenant, user=user, role=Membership.Role.INVIGILATOR
    )
    invigilator = Invigilator.objects.create(tenant=case.tenant, membership=membership)
    room = Room.objects.create(tenant=case.tenant, code="STAGE5-CONCURRENT", name="Room", capacity=20)
    case.exam_room = ExamRoom.objects.create(
        tenant=case.tenant, exam=case.exam, room=room, capacity=20
    )
    case.assignment = Assignment.objects.create(
        tenant=case.tenant, exam_room=case.exam_room, invigilator=invigilator
    )


class SessionConcurrencyCases(TransactionTestCase):
    """Separate connections exercise the common tenant mutation lock."""

    def setUp(self):
        room_fixture(self)

    def run_together(self, operation):
        barrier = Barrier(3)

        def worker(index):
            close_old_connections()
            request = SimpleNamespace(
                user=self.user, headers={}, session=dict(self.request.session)
            )
            try:
                barrier.wait(timeout=10)
                try:
                    operation(request, index)
                    return "success"
                except HttpError as exc:
                    return exc.status_code
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(worker, 0)
            second = pool.submit(worker, 1)
            barrier.wait(timeout=10)
            return sorted([first.result(timeout=30), second.result(timeout=30)], key=str)

    def test_concurrent_open_has_one_winner_and_one_conflict(self):
        results = self.run_together(lambda request, _: open_session(request, self.exam_room.id))
        self.assertCountEqual(results, ["success", 409])
        self.assertEqual(RoomSession.objects.filter(exam_room=self.exam_room).count(), 1)
        self.assertEqual(AuditEvent.objects.filter(action="session.opened", outcome="success").count(), 1)

    def test_concurrent_close_preserves_one_snapshot_and_history_event(self):
        session = open_session(self.request, self.exam_room.id)
        results = self.run_together(
            lambda request, _: close_session(request, session.id, session.version, "Concurrent close")
        )
        self.assertCountEqual(results, ["success", 409])
        session.refresh_from_db()
        self.assertEqual(session.status, "closed")
        self.assertEqual(session.version, 2)
        self.assertIsNotNone(session.closure_snapshot)
        self.assertEqual(Change.objects.filter(object_id=session.id, kind="session.closed").count(), 1)
        self.assertEqual(AuditEvent.objects.filter(action="session.closed", outcome="success").count(), 1)

    def test_concurrent_reopen_preserves_original_closure_snapshot(self):
        session = open_session(self.request, self.exam_room.id)
        session = close_session(self.request, session.id, session.version, "Initial close")
        original_snapshot = session.closure_snapshot
        results = self.run_together(
            lambda request, _: reopen_session(request, session.id, session.version, "Concurrent reopen")
        )
        self.assertCountEqual(results, ["success", 409])
        session.refresh_from_db()
        self.assertEqual(session.status, "open")
        self.assertEqual(session.version, 3)
        self.assertEqual(session.closure_snapshot, original_snapshot)
        self.assertEqual(Change.objects.filter(object_id=session.id, kind="session.reopened").count(), 1)


    def test_concurrent_confirmation_creates_one_allocation(self):
        from uuid import uuid4

        self.member.role = Membership.Role.EXAM_ADMIN
        self.member.permissions = ["allocations.read", "allocations.write"]
        self.member.save(update_fields=["role", "permissions"])
        eligibility = registry.Eligibility.objects.create(
            tenant=self.tenant, student=self.student, exam=self.exam, subject=self.subject,
            status="eligible", verified_by=self.user, verified_at=timezone.now(),
            student_version=self.student.version,
        )
        registration = registry.ExamRegistration.objects.create(
            tenant=self.tenant, student=self.student, exam=self.exam, subject=self.subject,
            eligibility=eligibility, status="registered",
        )
        rows = [{
            "registration_id": str(registration.id),
            "exam_room_id": str(self.exam_room.id),
            "seat": 1,
        }]
        issued = preview(self.request, rows)
        self.assertTrue(issued["valid"])
        results = self.run_together(
            lambda request, _: commit(request, rows, uuid4(), issued["token"])
        )
        self.assertCountEqual(results, ["success", 409])
        self.assertEqual(Allocation.objects.filter(registration=registration, active=True).count(), 1)
        self.assertEqual(Confirmation.objects.count(), 1)
        self.assertEqual(Change.objects.filter(kind="allocation.created").count(), 1)

    def test_concurrent_replacements_reject_the_stale_version(self):
        from uuid import uuid4
        from .assignment_changes import replace

        self.member.permissions.extend([
            "invigilators.assign", "attendance.force_invigilator_assignment"
        ])
        self.member.save(update_fields=["permissions"])
        targets = []
        for index in (1, 2):
            user = get_user_model().objects.create_user(
                username=f"stage5-concurrent-replacement-{index}", password="test-only"
            )
            membership = Membership.objects.create(
                tenant=self.tenant, user=user, role=Membership.Role.INVIGILATOR
            )
            targets.append(Invigilator.objects.create(
                tenant=self.tenant, membership=membership
            ))

        original_version = self.assignment.version
        results = self.run_together(
            lambda request, index: replace(
                request, self.exam_room.id, targets[index].id, original_version,
                "Concurrent synthetic replacement", uuid4(),
            )
        )
        self.assertCountEqual(results, ["success", 409])
        active = Assignment.objects.get(exam_room=self.exam_room, active=True)
        self.assertIn(active.invigilator_id, [target.id for target in targets])
        self.assertEqual(active.version, original_version + 1)
        self.assertEqual(Change.objects.filter(kind="assignment.replaced").count(), 2)
        self.assertEqual(AuditEvent.objects.filter(action="assignment.replaced", outcome="success").count(), 1)

class SessionHttpNegativeCases(TestCase):
    """Exercise Ninja responses; service-only assertions cannot verify these boundaries."""

    def setUp(self):
        room_fixture(self)

    def sign_in(self, client=None):
        client = client or self.client
        client.force_login(self.user)
        session = client.session
        session["attendance_tenant_id"] = str(self.tenant.id)
        session["attendance_access_session"] = str(self.access.id)
        session.save()
        return client

    def test_invalid_allocation_returns_structured_409_and_denial_audit(self):
        eligibility = registry.Eligibility.objects.create(
            tenant=self.tenant, student=self.student, exam=self.exam, subject=self.subject,
            status="eligible", verified_by=self.user, verified_at=timezone.now(),
            student_version=self.student.version,
        )
        registration = registry.ExamRegistration.objects.create(
            tenant=self.tenant, student=self.student, exam=self.exam, subject=self.subject,
            eligibility=eligibility, status="withdrawn",
        )
        from .models import Allocation
        allocation = Allocation.objects.create(
            tenant=self.tenant, registration=registration, exam_room=self.exam_room, seat=1
        )
        self.sign_in()
        response = self.client.post(
            "/api/v1/allocation/sessions/open",
            data=json.dumps({"exam_room_id": str(self.exam_room.id)}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 409)
        body = response.json()
        self.assertIn(
            {"allocation_id": str(allocation.id), "code": "registration_not_active"},
            body["issues"],
        )
        self.assertEqual(RoomSession.objects.count(), 0)
        self.assertTrue(
            AuditEvent.objects.filter(action="session.open", outcome="conflict").exists()
        )

    def test_conflicting_tenant_header_denies_without_foreign_identifiers(self):
        self.sign_in()
        response = self.client.post(
            "/api/v1/allocation/sessions/open",
            data=json.dumps({"exam_room_id": str(self.exam_room.id)}),
            content_type="application/json",
            HTTP_X_TENANT_ID=str(self.other.id),
        )
        self.assertEqual(response.status_code, 403)
        self.assertNotIn(str(self.other.id), response.content.decode())
        self.assertFalse(RoomSession.objects.exists())
        self.assertTrue(
            AuditEvent.objects.filter(action="session.open", outcome="denied").exists()
        )

    def test_unauthenticated_open_is_denied_without_session_write(self):
        response = self.client.post(
            "/api/v1/allocation/sessions/open",
            data=json.dumps({"exam_room_id": str(self.exam_room.id)}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 401)
        self.assertFalse(RoomSession.objects.exists())

    def test_csrf_rejection_precedes_session_write(self):
        client = self.sign_in(Client(enforce_csrf_checks=True))
        response = client.post(
            "/api/v1/allocation/sessions/open",
            data=json.dumps({"exam_room_id": str(self.exam_room.id)}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(RoomSession.objects.exists())

    def test_stale_replacement_version_cannot_replace_a_new_assignment(self):
        # A replacement creates a new Assignment row. A caller holding the old
        # version must not be able to replace that new row without reloading it.
        from uuid import uuid4
        from .assignment_changes import replace

        self.member.permissions.extend([
            "invigilators.assign", "attendance.force_invigilator_assignment"
        ])
        self.member.save(update_fields=["permissions"])
        targets = []
        for index in (1, 2):
            user = get_user_model().objects.create_user(
                username=f"stage5-replacement-{index}", password="test-only"
            )
            membership = Membership.objects.create(
                tenant=self.tenant, user=user, role=Membership.Role.INVIGILATOR
            )
            targets.append(Invigilator.objects.create(
                tenant=self.tenant, membership=membership
            ))

        original_version = self.assignment.version
        first_key = uuid4()
        first = replace(
            self.request, self.exam_room.id, targets[0].id, original_version,
            "First synthetic replacement", first_key,
        )
        self.assertEqual(first.version, original_version + 1)
        self.assertEqual(replace(
            self.request, self.exam_room.id, targets[0].id, original_version,
            "First synthetic replacement", first_key,
        ).id, first.id)
        with self.assertRaises(HttpError) as caught:
            replace(
                self.request, self.exam_room.id, targets[1].id, original_version,
                "Stale synthetic replacement", uuid4(),
            )
        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(
            list(Assignment.objects.filter(exam_room=self.exam_room, active=True)
                 .values_list("id", flat=True)),
            [first.id],
        )


