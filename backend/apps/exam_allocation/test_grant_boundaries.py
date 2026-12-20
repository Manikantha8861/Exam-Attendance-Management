"""Emergency grant regression cases using synthetic data; not executed."""
from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import transaction
from django.test import TestCase, override_settings
from django.utils import timezone
from ninja.errors import HttpError

from apps.identity.grants import issue_grant, require_emergency_grant
from apps.identity.models import AccessSession, EmergencyGrant
from apps.tenancy.models import Membership, Tenant


def allow_synthetic_scope(*, tenant_id, exam_id, room_id):
    return True


@override_settings(
    ATTENDANCE_EMERGENCY_APPROVER_ROLES=["exam_supervisor"],
    ATTENDANCE_SCOPE_VALIDATOR="apps.exam_allocation.test_grant_boundaries.allow_synthetic_scope",
)
class EmergencyGrantBoundariesTests(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(name="Test institution")
        self.approver = get_user_model().objects.create_user(username="approver-test", password="test-only")
        self.recipient = get_user_model().objects.create_user(username="recipient-test", password="test-only")
        self.approver_membership = Membership.objects.create(
            tenant=self.tenant, user=self.approver, role=Membership.Role.EXAM_SUPERVISOR,
            permissions=["attendance.emergency_grant.manage"])
        self.recipient_membership = Membership.objects.create(
            tenant=self.tenant, user=self.recipient, role=Membership.Role.EXAM_SUPERVISOR,
            permissions=["attendance.force_invigilator_assignment"])
        self.approver_session = self.make_session(self.approver)
        self.recipient_session = self.make_session(self.recipient)
        self.approver_request = self.make_request(self.approver, self.approver_session)
        self.recipient_request = self.make_request(self.recipient, self.recipient_session)
        self.exam, self.room = uuid4(), uuid4()

    def make_session(self, user):
        return AccessSession.objects.create(user=user, tenant=self.tenant,
            expires_at=timezone.now() + timedelta(minutes=40),
            step_up_at=timezone.now(), step_up_method="webauthn")

    def make_request(self, user, access):
        return SimpleNamespace(user=user, headers={}, session={
            "attendance_tenant_id": str(self.tenant.id), "attendance_access_session": str(access.id)})

    def create_grant(self):
        return issue_grant(self.approver_request, recipient_session_id=self.recipient_session.id,
            permission="attendance.force_invigilator_assignment", exam_id=self.exam,
            room_id=self.room, minutes=30, reason="Synthetic emergency reason")

    def check_grant(self, grant, exam=None, room=None):
        with transaction.atomic():
            return require_emergency_grant(self.recipient_request, grant_id=grant.id,
                permission="attendance.force_invigilator_assignment",
                exam_id=exam or self.exam, room_id=room or self.room)

    def test_scope_and_expiry_and_revocation(self):
        grant = self.create_grant()
        self.check_grant(grant)
        with self.assertRaises(HttpError):
            self.check_grant(grant, exam=uuid4())
        with self.assertRaises(HttpError):
            self.check_grant(grant, room=uuid4())
        grant.expires_at = timezone.now() - timedelta(seconds=1)
        grant.save(update_fields=["expires_at"])
        with self.assertRaises(HttpError):
            self.check_grant(grant)
        grant.expires_at = timezone.now() + timedelta(minutes=1)
        grant.revoked_at = timezone.now()
        grant.save(update_fields=["expires_at", "revoked_at"])
        with self.assertRaises(HttpError):
            self.check_grant(grant)

    def test_self_approval_and_excess_duration_rejected(self):
        for recipient, duration in ((self.approver_session.id, 5), (self.recipient_session.id, 31)):
            with self.subTest(duration=duration), self.assertRaises(HttpError):
                issue_grant(self.approver_request, recipient_session_id=recipient,
                    permission="attendance.force_invigilator_assignment",
                    exam_id=self.exam, room_id=self.room, minutes=duration, reason="Synthetic emergency reason")

    def test_stale_step_up_and_inactive_approver_rejected(self):
        self.approver_session.step_up_at = timezone.now() - timedelta(minutes=11)
        self.approver_session.save(update_fields=["step_up_at"])
        with self.assertRaises(HttpError):
            self.create_grant()
        self.approver_session.step_up_at = timezone.now()
        self.approver_session.save(update_fields=["step_up_at"])
        self.approver_membership.is_active = False
        self.approver_membership.save(update_fields=["is_active"])
        with self.assertRaises(HttpError):
            self.create_grant()