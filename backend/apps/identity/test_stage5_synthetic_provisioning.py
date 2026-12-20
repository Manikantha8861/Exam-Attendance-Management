"""Focused tests for isolated synthetic TOTP provisioning; do not run on shared databases."""
import base64
import time
from unittest.mock import MagicMock, patch

from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings

from apps.identity.management.commands import provision_stage5_synthetic as provision
from apps.identity.models import Authenticator
from apps.tenancy.models import Membership, Tenant
from apps.identity.totp_service import _code
from apps.student_registry import tests as registry_tests


class SyntheticPreflightCases(SimpleTestCase):
    @override_settings(APP_ENV="production")
    def test_production_is_rejected_before_docker_or_database(self):
        with patch.object(provision, "_inspect_container") as inspect:
            with self.assertRaises(CommandError):
                provision._preflight()
        inspect.assert_not_called()

    def test_wrong_database_is_rejected_before_docker(self):
        fake_settings = MagicMock(APP_ENV="test", DATABASES={"default": {
            "ENGINE": "django.db.backends.postgresql", "NAME": "unsafe",
            "USER": "unsafe", "HOST": "127.0.0.1", "PORT": "59422",
        }})
        with patch.object(provision, "settings", fake_settings), \
             patch.object(provision, "_inspect_container") as inspect:
            with self.assertRaises(CommandError):
                provision._preflight()
        inspect.assert_not_called()

    def test_docker_failure_is_fail_closed(self):
        with patch.object(provision.subprocess, "run", side_effect=OSError):
            with self.assertRaises(CommandError):
                provision._inspect_container()

    def test_code_confirmation_and_expiry(self):
        secret = b"synthetic-secret-only"
        now = 1800000000
        code = _code(secret, now // 30)
        self.assertEqual(provision._confirm(secret, 10, lambda _: code, lambda: now, lambda: 1), now // 30)
        with self.assertRaises(CommandError):
            provision._confirm(secret, 1, lambda _: code, lambda: now, lambda: 1)

    def test_invalid_codes_are_limited(self):
        with self.assertRaises(CommandError):
            provision._confirm(b"synthetic-secret-only", 10, lambda _: "invalid", lambda: 1800000000, lambda: 1)


class SyntheticProvisioningCases(TestCase):
    def setUp(self):
        registry_tests.RegistryTests.setUp(self)
        self.encryption_key = Fernet.generate_key()
        key_settings = self.settings(ATTENDANCE_TOTP_ENCRYPTION_KEY=self.encryption_key.decode())
        key_settings.enable()
        self.addCleanup(key_settings.disable)
        console = patch.object(provision, "_require_console")
        console.start()
        self.addCleanup(console.stop)

    def test_environment_change_refuses_writes(self):
        before = get_user_model().objects.count()
        with patch.object(provision, "_preflight", return_value=("changed", "127.0.0.1")):
            with self.assertRaises(CommandError):
                provision._provision("synthetic-password", b"secret", time.monotonic() + 60, ("expected", "127.0.0.1"))
        self.assertEqual(get_user_model().objects.count(), before)

    def test_confirmed_enrollment_stores_ciphertext_and_consumes_counter(self):
        key = self.encryption_key
        secret = b"synthetic-secret-only"
        ciphertext = Fernet(key).encrypt(base64.b32encode(secret)).decode()
        environment = ("synthetic-container", "127.0.0.1")
        with patch.object(provision, "_preflight", return_value=environment), \
             patch.object(provision, "_confirm", return_value=123):
            member_id, factor_id = provision._provision("synthetic-password", secret, time.monotonic() + 60, environment)
        factor = Authenticator.objects.get(id=factor_id)
        self.assertIsNotNone(member_id)
        self.assertIsNotNone(factor.verified_at)
        self.assertEqual(Fernet(key).decrypt(factor.encrypted_totp_secret.encode()), base64.b32encode(secret))
        self.assertNotIn(base64.b32encode(secret).decode(), factor.encrypted_totp_secret)
        self.assertEqual(factor.last_totp_counter, 123)

    def test_existing_synthetic_account_is_not_overwritten(self):
        User = get_user_model()
        User.objects.create_user(username=provision.USER_NAME, password="existing-synthetic-password")
        before = User.objects.count()
        environment = ("synthetic-container", "127.0.0.1")
        with patch.object(provision, "_preflight", return_value=environment), \
             patch.object(provision, "_confirm", return_value=1):
            with self.assertRaises(CommandError):
                provision._provision("new-synthetic-password", b"secret", time.monotonic() + 60, environment)
        self.assertEqual(User.objects.count(), before)

    def test_enrollment_code_cannot_be_reused_for_normal_step_up(self):
        from types import SimpleNamespace
        from django.utils import timezone
        from ninja.errors import HttpError
        from apps.identity.models import AccessSession
        from apps.identity.totp_service import verify_password_totp
        from apps.tenancy.models import Membership

        key = self.encryption_key
        secret = b"synthetic-secret-only"
        encoded = base64.b32encode(secret)
        now = int(time.time())
        counter = now // 30
        environment = ("synthetic-container", "127.0.0.1")
        with patch.object(provision, "_preflight", return_value=environment), \
             patch.object(provision, "_confirm", return_value=counter):
            member_id, factor_id = provision._provision(
                "synthetic-password", secret, time.monotonic() + 60, environment
            )
        member = Membership.objects.get(id=member_id)
        access = AccessSession.objects.create(
            tenant=member.tenant, user=member.user,
            expires_at=timezone.now() + __import__("datetime").timedelta(minutes=30),
        )
        request = SimpleNamespace(
            user=member.user, headers={}, META={"REMOTE_ADDR": "127.0.0.1"},
            session={"attendance_tenant_id": str(member.tenant_id),
                     "attendance_access_session": str(access.id)},
        )
        with self.settings(ATTENDANCE_TOTP_ENCRYPTION_KEY=key.decode()):
            with patch("apps.identity.totp_service.time.time", return_value=now):
                with self.assertRaises(HttpError):
                    verify_password_totp(request, member, password="synthetic-password",
                                         code=_code(secret, counter), authenticator_id=factor_id)
            with patch("apps.identity.totp_service.time.time", return_value=now + 30):
                verify_password_totp(request, member, password="synthetic-password",
                                     code=_code(secret, counter + 1), authenticator_id=factor_id)
        access.refresh_from_db()
        self.assertEqual(access.step_up_method, "password_mfa")
        self.assertIsNotNone(access.step_up_at)


    def test_expiry_during_preflight_creates_no_records(self):
        environment = ("synthetic-container", "127.0.0.1")
        deadline = time.monotonic() + 60
        def expired_preflight(*args):
            with patch.object(provision.time, "monotonic", return_value=deadline):
                pass
            return environment
        with patch.object(provision, "_preflight", side_effect=expired_preflight), \
             patch.object(provision, "_confirm", return_value=1), \
             patch.object(provision.time, "monotonic", side_effect=[0, deadline]):
            with self.assertRaises(CommandError):
                provision._provision("synthetic-password", b"secret", deadline, environment)
        self.assertFalse(Tenant.objects.filter(name=provision.TENANT_NAME).exists())
        self.assertFalse(get_user_model().objects.filter(username=provision.USER_NAME).exists())

    def test_expiry_after_lock_creates_no_records(self):
        environment = ("synthetic-container", "127.0.0.1")
        deadline = 10
        # Checks before confirmation, after confirmation, after preflight, then after lock.
        with patch.object(provision, "_preflight", return_value=environment), \
             patch.object(provision, "_confirm", return_value=1), \
             patch.object(provision.time, "monotonic", side_effect=[0, 0, 0, deadline]):
            with self.assertRaises(CommandError):
                provision._provision("synthetic-password", b"secret", deadline, environment)
        self.assertFalse(Tenant.objects.filter(name=provision.TENANT_NAME).exists())
        self.assertFalse(get_user_model().objects.filter(username=provision.USER_NAME).exists())

    def test_audit_failure_rolls_back_all_created_records(self):
        environment = ("synthetic-container", "127.0.0.1")
        with patch.object(provision, "_preflight", return_value=environment), \
             patch.object(provision, "_confirm", return_value=1), \
             patch.object(provision, "record_event", side_effect=RuntimeError("synthetic failure")):
            with self.assertRaises(RuntimeError):
                provision._provision("synthetic-password", b"secret", 
                                     time.monotonic() + 60, environment)
        self.assertFalse(Tenant.objects.filter(name=provision.TENANT_NAME).exists())
        self.assertFalse(get_user_model().objects.filter(username=provision.USER_NAME).exists())
        self.assertFalse(Membership.objects.filter(tenant__name=provision.TENANT_NAME).exists())
        self.assertFalse(Authenticator.objects.filter(user__username=provision.USER_NAME).exists())

    def test_failed_confirmation_creates_no_records(self):
        environment = ("synthetic-container", "127.0.0.1")
        with patch.object(provision, "_preflight", return_value=environment), \
             patch.object(provision, "_confirm", side_effect=CommandError("invalid")):
            with self.assertRaises(CommandError):
                provision._provision("synthetic-password", b"secret", 
                                     time.monotonic() + 60, environment)
        self.assertFalse(Tenant.objects.filter(name=provision.TENANT_NAME).exists())
        self.assertFalse(get_user_model().objects.filter(username=provision.USER_NAME).exists())
        self.assertFalse(Authenticator.objects.filter(user__username=provision.USER_NAME).exists())


    def test_real_confirmation_enrolls_with_configured_key(self):
        secret = b"synthetic-secret-only"
        now = int(time.time())
        expected_counter = now // 30
        code = _code(secret, expected_counter)
        original_confirm = provision._confirm
        environment = ("synthetic-container", "127.0.0.1")

        def confirm_with_controlled_input(value, deadline):
            return original_confirm(value, deadline, read_code=lambda _: code, clock=lambda: now)

        with patch.object(provision, "_preflight", return_value=environment),              patch.object(provision, "_confirm", side_effect=confirm_with_controlled_input):
            _, factor_id = provision._provision(
                "synthetic-password", secret, time.monotonic() + 60, environment
            )
        factor = Authenticator.objects.get(id=factor_id)
        self.assertIsNotNone(factor.verified_at)
        self.assertEqual(factor.last_totp_counter, expected_counter)
        self.assertEqual(Fernet(self.encryption_key).decrypt(
            factor.encrypted_totp_secret.encode()), base64.b32encode(secret))


class SyntheticContainerBoundaryCases(SimpleTestCase):
    def inspect_response(self, identity="a" * 64, port="59422"):
        import json
        values = [
            identity, "/" + provision.CONTAINER, True, "admiezo-stage5-disposable",
            "postgres:16.16", {"5432/tcp": [{"HostIp": "127.0.0.1", "HostPort": port}]},
            {"/var/lib/postgresql/data": ""}, [],
            {"bridge": {"IPAddress": "172.17.0.2"}},
        ]
        return MagicMock(stdout="\n".join(json.dumps(value) for value in values))

    def test_container_replacement_is_rejected(self):
        with patch.object(provision.subprocess, "run", return_value=self.inspect_response()):
            with self.assertRaises(CommandError):
                provision._inspect_container("b" * 64)

    def test_mapping_mismatch_is_rejected(self):
        with patch.object(provision.subprocess, "run", return_value=self.inspect_response(port="1234")):
            with self.assertRaises(CommandError):
                provision._inspect_container("a" * 64)

    def test_docker_daemon_failure_is_rejected(self):
        import subprocess
        with patch.object(provision.subprocess, "run", side_effect=subprocess.TimeoutExpired("docker", 10)):
            with self.assertRaises(CommandError):
                provision._inspect_container("a" * 64)

    def test_database_identity_mismatch_is_rejected(self):
        fake_settings = MagicMock(APP_ENV="test", DATABASES={"default": {
            "ENGINE": "django.db.backends.postgresql", "NAME": provision.DATABASE,
            "USER": provision.DATABASE, "HOST": "127.0.0.1", "PORT": provision.PORT,
        }})
        cursor = MagicMock()
        cursor.__enter__.return_value.fetchone.return_value = (
            "wrong-database", provision.DATABASE, "172.17.0.2/32", 5432
        )
        fake_connection = MagicMock()
        fake_connection.cursor.return_value = cursor
        with patch.object(provision, "settings", fake_settings), \
             patch.object(provision, "_inspect_container", return_value=("a" * 64, "172.17.0.2")), \
             patch.object(provision, "connection", fake_connection):
            with self.assertRaises(CommandError):
                provision._preflight("a" * 64)

    def test_attempt_limit_never_reads_more_than_three_codes(self):
        reader = MagicMock(return_value="invalid")
        with self.assertRaises(CommandError):
            provision._confirm(b"synthetic-secret-only", 10, reader, lambda: 1800000000, lambda: 1)
        self.assertEqual(reader.call_count, 3)

    def test_redirected_console_is_rejected(self):
        with patch.object(provision.os, "name", "nt"),              patch.object(provision.sys.stdin, "isatty", return_value=False):
            with self.assertRaises(CommandError):
                provision._require_console()



class SyntheticHelperBoundaryCases(SimpleTestCase):
    def test_redirected_input_refuses_direct_helper(self):
        with patch.object(provision.os, "name", "nt"),              patch.object(provision.sys.stdin, "isatty", return_value=False),              patch.object(provision, "_preflight") as preflight:
            with self.assertRaises(CommandError):
                provision._provision("password", b"secret", time.monotonic() + 60, ("id", "ip"))
        preflight.assert_not_called()

    def test_redirected_output_refuses_direct_helper(self):
        with patch.object(provision.os, "name", "nt"),              patch.object(provision.sys.stdin, "isatty", return_value=True),              patch.object(provision.sys.stdout, "isatty", return_value=False),              patch.object(provision, "_preflight") as preflight:
            with self.assertRaises(CommandError):
                provision._provision("password", b"secret", time.monotonic() + 60, ("id", "ip"))
        preflight.assert_not_called()

    def test_alternative_cipher_argument_is_not_accepted(self):
        with self.assertRaises(TypeError):
            provision._provision("password", b"secret", time.monotonic() + 60,
                                 ("id", "ip"), cipher=Fernet(Fernet.generate_key()))

    def test_missing_or_invalid_key_refuses_before_preflight(self):
        for key in ("", "invalid-key"):
            with self.subTest(key=key),                  self.settings(ATTENDANCE_TOTP_ENCRYPTION_KEY=key),                  patch.object(provision, "_require_console"),                  patch.object(provision, "_preflight") as preflight:
                with self.assertRaises(CommandError):
                    provision._provision("password", b"secret", time.monotonic() + 60, ("id", "ip"))
                preflight.assert_not_called()
