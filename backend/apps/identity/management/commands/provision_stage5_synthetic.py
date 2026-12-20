"""Interactive synthetic provisioning on a trusted local Docker host.

Use a private Windows console with recording and transcripts disabled. The host
or an observer can still capture console secrets. Docker and PostgreSQL
metadata are operational checks, not cryptographic attestation.
"""
import base64
import getpass
import hmac
import ipaddress
import json
import os
import secrets
import subprocess
import sys
import time
from datetime import timedelta

from cryptography.fernet import Fernet
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone

from apps.identity.audit import record_event
from apps.identity.models import Authenticator
from apps.identity.totp_service import _code
from apps.tenancy.models import Membership, Tenant


CONTAINER = "admiezo-stage5-28c357c3cb82"
DATABASE = "stage5_28c357c3cb82"
PORT = "59422"
ENROLL_SECONDS = 300
MAX_ATTEMPTS = 3
TENANT_NAME = "STAGE5 SYNTHETIC TENANT"
USER_NAME = "stage5-synthetic-supervisor"


def _inspect_container(container_id=None):
    # Do not request or display container environment values.
    fields = (
        '{{json .Id}}', '{{json .Name}}', '{{json .State.Running}}',
        '{{json (index .Config.Labels "purpose")}}', '{{json .Config.Image}}',
        '{{json .NetworkSettings.Ports}}', '{{json .HostConfig.Tmpfs}}',
        '{{json .Mounts}}', '{{json .NetworkSettings.Networks}}',
    )
    try:
        proc = subprocess.run(
            ["docker", "inspect", "--format", "\n".join(fields), container_id or CONTAINER],
            capture_output=True, text=True, timeout=10, check=True,
        )
        values = [json.loads(line) for line in proc.stdout.splitlines()]
        if len(values) != len(fields):
            raise ValueError("Unexpected container inspection")
        identity, name, running, purpose, image, ports, tmpfs, mounts, networks = values
        if (not isinstance(identity, str) or len(identity) != 64
                or any(c not in "0123456789abcdef" for c in identity)
                or (container_id is not None and identity != container_id)
                or name != "/" + CONTAINER or running is not True
                or purpose != "admiezo-stage5-disposable"
                or not image.startswith("postgres:16")):
            raise ValueError("Container identity mismatch")
        bindings = ports.get("5432/tcp") or []
        if bindings != [{"HostIp": "127.0.0.1", "HostPort": PORT}]:
            raise ValueError("PostgreSQL port binding mismatch")
        if any(value for key, value in ports.items() if key != "5432/tcp"):
            raise ValueError("Unexpected exposed port")
        if mounts or not isinstance(tmpfs, dict) or "/var/lib/postgresql/data" not in tmpfs:
            raise ValueError("Storage is not confirmed tmpfs-only")
        addresses = [item.get("IPAddress") for item in networks.values() if item.get("IPAddress")]
        if len(addresses) != 1:
            raise ValueError("Ambiguous container network")
        address = str(ipaddress.ip_address(addresses[0]))
        # PGDATA can differ from the image default; inspect it without the password.
        pgdata = subprocess.run(
            ["docker", "exec", identity, "sh", "-c", 'printf "%s" "$PGDATA"'],
            capture_output=True, text=True, timeout=10, check=True,
        ).stdout
        if pgdata != "/var/lib/postgresql/data":
            raise ValueError("Unexpected data directory")
        return identity, address
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError, AttributeError):
        raise CommandError("Disposable Docker verification failed; no writes performed.") from None


def _preflight(container_id=None):
    if settings.APP_ENV != "test" or set(settings.DATABASES) != {"default"}:
        raise CommandError("Test-only single-database environment required.")
    db = settings.DATABASES["default"]
    if (db["ENGINE"] != "django.db.backends.postgresql" or db["NAME"] != DATABASE
            or db["USER"] != DATABASE or db["HOST"] != "127.0.0.1"
            or str(db["PORT"]) != PORT or db.get("OPTIONS")):
        raise CommandError("Disposable database configuration mismatch.")
    identity, address = _inspect_container(container_id)
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_database(), current_user, inet_server_addr()::text, inet_server_port()")
            name, user, server, server_port = cursor.fetchone()
        if (name != DATABASE or user != DATABASE or server is None
                or str(ipaddress.ip_interface(server).ip) != address or server_port != 5432):
            raise ValueError("Connected server mismatch")
    except Exception:
        raise CommandError("Disposable database connection verification failed; no writes performed.") from None
    return identity, address


def _require_console():
    # A trusted local console is required; host-level observation is not prevented.
    if os.name != "nt" or not sys.stdin.isatty() or not sys.stdout.isatty():
        raise CommandError("An attached Windows interactive console is required.")
    import ctypes
    for stream in (-10, -11):
        handle = ctypes.windll.kernel32.GetStdHandle(stream)
        mode = ctypes.c_ulong()
        if not ctypes.windll.kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            raise CommandError("An attached Windows console is required.")


def _console_secret(secret):
    _require_console()
    import ctypes
    handle = ctypes.windll.kernel32.GetStdHandle(-11)
    text = "Enter this one-time enrollment secret in your authenticator: " + secret + "\n"
    written = ctypes.c_ulong()
    if not ctypes.windll.kernel32.WriteConsoleW(handle, text, len(text), ctypes.byref(written), None):
        raise CommandError("Unable to display enrollment secret on the console.")


def _confirm(secret, deadline, read_code=getpass.getpass, clock=time.time, monotonic=time.monotonic):
    for _ in range(MAX_ATTEMPTS):
        if monotonic() >= deadline:
            break
        code = read_code("Authenticator code: ").strip()
        if monotonic() >= deadline:
            break
        current = int(clock()) // 30
        if len(code) == 6 and code.isascii() and code.isdigit():
            for counter in (current, current - 1, current + 1):
                if counter >= 0 and hmac.compare_digest(_code(secret, counter), code):
                    return counter
    raise CommandError("Enrollment confirmation failed or expired; no writes performed.")


def _check_deadline(deadline):
    if time.monotonic() >= deadline:
        raise CommandError("Enrollment expired; no writes performed.")


def _provision(password, secret, deadline, expected_environment):
    # Direct callers must also pass console, key, isolation and confirmation checks.
    _require_console()
    try:
        key = settings.ATTENDANCE_TOTP_ENCRYPTION_KEY
        if not isinstance(key, str) or not key:
            raise ValueError("Invalid key")
        cipher = Fernet(key.encode("ascii"))
    except (AttributeError, ValueError, TypeError, UnicodeError):
        raise CommandError("A valid isolated TOTP encryption key is required.") from None
    _check_deadline(deadline)
    if _preflight(expected_environment[0]) != expected_environment:
        raise CommandError("Disposable environment changed; no writes performed.")
    counter = _confirm(secret, deadline)
    _check_deadline(deadline)
    encrypted_secret = cipher.encrypt(base64.b32encode(secret)).decode("ascii")
    if _preflight(expected_environment[0]) != expected_environment:
        raise CommandError("Disposable environment changed; no writes performed.")
    _check_deadline(deadline)
    with transaction.atomic():
        # Serialize competing invocations before checking synthetic identifiers.
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(%s, %s)", [1937007216, 5])
        _check_deadline(deadline)
        if _preflight(expected_environment[0]) != expected_environment:
            raise CommandError("Disposable environment changed; no writes performed.")
        _check_deadline(deadline)
        User = get_user_model()
        if User.objects.filter(username=USER_NAME).exists() or Tenant.objects.filter(name=TENANT_NAME).exists():
            raise CommandError("Synthetic account or tenant already exists; no changes performed.")
        _check_deadline(deadline)
        tenant = Tenant.objects.create(name=TENANT_NAME)
        user = User.objects.create_user(username=USER_NAME, password=password)
        member = Membership.objects.create(
            tenant=tenant, user=user, role=Membership.Role.EXAM_SUPERVISOR,
            permissions=["allocations.read", "attendance.session.open",
                         "attendance.session.close", "attendance.session.reopen"],
        )
        if Authenticator.objects.filter(user=user).exists():
            raise CommandError("Authenticator conflict; no changes performed.")
        factor = Authenticator.objects.create(
            user=user, kind=Authenticator.Kind.TOTP, encrypted_totp_secret=encrypted_secret,
            verified_at=timezone.now(), last_totp_counter=counter,
        )
        record_event(action="synthetic.totp.enrolled", outcome="success", actor=user, tenant=tenant,
                     target_type="Authenticator", target_id=factor.id)
        return member.id, factor.id


class Command(BaseCommand):
    help = "Interactively provision one synthetic Stage 5 supervisor in the verified disposable environment."

    def handle(self, *args, **options):
        _require_console()
        initial = _preflight()
        if getpass.getpass("Type PROVISION-STAGE5 to confirm: ") != "PROVISION-STAGE5":
            raise CommandError("Provisioning cancelled.")
        password = getpass.getpass("New synthetic account password: ")
        if len(password) < 12 or password != getpass.getpass("Repeat synthetic account password: "):
            raise CommandError("Password confirmation failed or password is too short.")
        secret = secrets.token_bytes(20)
        encoded = base64.b32encode(secret).decode("ascii")
        deadline = time.monotonic() + ENROLL_SECONDS
        _console_secret(encoded)
        member_id, factor_id = _provision(password, secret, deadline, initial)
        self.stdout.write("Synthetic supervisor enrolled. Membership ID: %s; authenticator ID: %s" %
                          (member_id, factor_id))



