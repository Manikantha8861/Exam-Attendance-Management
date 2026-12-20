from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import transaction
from django.test import TestCase, override_settings
from django.utils import timezone
from ninja.errors import HttpError

from apps.tenancy.models import Membership, Tenant
from apps.tenancy.services import resolve_membership, require_permission
from .models import AccessSession, AuditEvent, EmergencyGrant
from .sessions import revoke_access_session
from .step_up import require_recent_step_up


def validate_scope_for_test(*, tenant_id, exam_id, room_id):
    return False


class IdentityFoundationTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="synthetic-user", password="test-only-password")
        self.tenant = Tenant.objects.create(name="Synthetic college")
        self.membership = Membership.objects.create(
            user=self.user, tenant=self.tenant, role=Membership.Role.EXAM_ADMIN,
            permissions=["attendance.force_invigilator_assignment"],
        )
        self.access = AccessSession.objects.create(
            user=self.user, tenant=self.tenant, expires_at=timezone.now() + timedelta(minutes=30),
        )
        self.request = SimpleNamespace(
            user=self.user, headers={},
            session={"attendance_tenant_id": str(self.tenant.id),
                     "attendance_access_session": str(self.access.id)},
        )

    def test_membership_rejects_conflicting_header(self):
        self.request.headers["X-Tenant-Id"] = str(uuid4())
        with self.assertRaises(HttpError):
            resolve_membership(self.request)

    def test_membership_rejects_inactive_membership(self):
        self.membership.is_active = False
        self.membership.save(update_fields=["is_active"])
        with self.assertRaises(HttpError):
            resolve_membership(self.request)

    def test_permission_requires_explicit_grant(self):
        with self.assertRaises(HttpError):
            require_permission(self.request, "attendance.unassigned",
                               eligible_roles={Membership.Role.EXAM_ADMIN})

    def test_step_up_expires_at_ten_minutes(self):
        self.access.step_up_at = timezone.now() - timedelta(minutes=11)
        self.access.step_up_method = "webauthn"
        self.access.save(update_fields=["step_up_at", "step_up_method"])
        with self.assertRaises(HttpError):
            require_recent_step_up(self.request, self.membership)

    def test_revocation_invalidates_session_and_grants(self):
        self.access.step_up_at = timezone.now()
        self.access.step_up_method = "webauthn"
        self.access.save(update_fields=["step_up_at", "step_up_method"])
        grant = EmergencyGrant.objects.create(
            tenant=self.tenant, recipient_session=self.access, issued_by=self.user,
            permission="attendance.force_invigilator_assignment",
            exam_id=uuid4(), room_id=uuid4(), reason="Synthetic test reason",
            expires_at=timezone.now() + timedelta(minutes=10),
        )
        with transaction.atomic():
            access = AccessSession.objects.select_for_update().get(id=self.access.id)
            revoke_access_session(access, actor=self.user, reason="test")
        grant.refresh_from_db()
        self.assertIsNotNone(grant.revoked_at)
        with self.assertRaises(HttpError):
            resolve_membership(self.request)
        self.assertTrue(AuditEvent.objects.filter(action="auth.session_revoked").exists())

    def test_audit_instance_cannot_be_modified(self):
        event = AuditEvent.objects.create(action="test", outcome="success", tenant=self.tenant)
        event.action = "changed"
        with self.assertRaises(ValueError):
            event.save()
        with self.assertRaises(ValueError):
            event.delete()

    @override_settings(ATTENDANCE_EMERGENCY_APPROVER_ROLES=[])
    def test_emergency_issuance_disabled_without_policy(self):
        from .grants import issue_grant

        with self.assertRaises(HttpError):
            issue_grant(self.request, recipient_session_id=uuid4(),
                        permission="attendance.force_invigilator_assignment",
                        exam_id=uuid4(), room_id=uuid4(), minutes=10, reason="Synthetic reason")

    def test_password_login_and_logout(self):
        response = self.client.post("/api/v1/auth/login", {
            "username": "synthetic-user", "password": "test-only-password",
            "membership_id": str(self.membership.id),
        }, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.assertIn("session_id", response.json())
        self.assertEqual(self.client.get("/api/v1/auth/me").status_code, 200)
        self.assertEqual(self.client.post("/api/v1/auth/logout").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/auth/me").status_code, 401)

    def test_login_requires_csrf(self):
        from django.test import Client

        client = Client(enforce_csrf_checks=True)
        response = client.post("/api/v1/auth/login", {
            "username": "synthetic-user", "password": "test-only-password",
            "membership_id": str(self.membership.id),
        }, content_type="application/json")
        self.assertEqual(response.status_code, 403)

    def test_invalid_password_does_not_create_session(self):
        before = AccessSession.objects.count()
        response = self.client.post("/api/v1/auth/login", {
            "username": "synthetic-user", "password": "incorrect-test-password",
            "membership_id": str(self.membership.id),
        }, content_type="application/json")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(AccessSession.objects.count(), before)
        self.assertTrue(AuditEvent.objects.filter(action="auth.login", outcome="denied").exists())

    def test_totp_replay_is_rejected(self):
        import base64
        import time

        from cryptography.fernet import Fernet
        from .models import Authenticator
        from .totp_service import _code, verify_password_totp

        key = Fernet.generate_key()
        secret = b"synthetic-test-secret"
        authenticator = Authenticator.objects.create(
            user=self.user, kind=Authenticator.Kind.TOTP, verified_at=timezone.now(),
            encrypted_totp_secret=Fernet(key).encrypt(base64.b32encode(secret)).decode(),
        )
        self.request.META = {"REMOTE_ADDR": "127.0.0.1"}
        code = _code(secret, int(time.time()) // 30)
        with self.settings(ATTENDANCE_TOTP_ENCRYPTION_KEY=key.decode()):
            verify_password_totp(self.request, self.membership, password="test-only-password",
                                 code=code, authenticator_id=authenticator.id)
            with self.assertRaises(HttpError):
                verify_password_totp(self.request, self.membership, password="test-only-password",
                                     code=code, authenticator_id=authenticator.id)
