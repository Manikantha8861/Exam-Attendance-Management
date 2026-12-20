import base64
import hashlib
import hmac
import re
import time

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from ninja.errors import HttpError

from apps.tenancy.services import resolve_membership
from .audit import record_event
from .models import Authenticator
from .sessions import active_session_for_request
from .throttle import check_attempt


def _code(secret, counter):
    digest = hmac.new(secret, counter.to_bytes(8, "big"), hashlib.sha1).digest()
    offset = digest[-1] & 15
    value = int.from_bytes(digest[offset:offset + 4], "big") & 0x7fffffff
    return f"{value % 1000000:06d}"


def verify_password_totp(request, membership, *, password, code, authenticator_id):
    check_attempt(request, purpose="password_totp", identifier=str(request.user.pk))
    if not request.user.check_password(password) or not re.fullmatch(r"[0-9]{6}", code):
        raise HttpError(401, "Authentication failed")
    key = settings.ATTENDANCE_TOTP_ENCRYPTION_KEY
    if not key:
        raise HttpError(503, "Authenticator verification is not configured")
    try:
        cipher = Fernet(key.encode())
    except (ValueError, TypeError):
        raise HttpError(503, "Authenticator verification is not configured") from None
    with transaction.atomic():
        membership = resolve_membership(request, lock=True)
        access = active_session_for_request(request, membership.tenant_id, lock=True)
        authenticator = Authenticator.objects.select_for_update().filter(
            id=authenticator_id, user=request.user, kind=Authenticator.Kind.TOTP,
            verified_at__isnull=False, revoked_at__isnull=True,
        ).first()
        if not authenticator or not authenticator.encrypted_totp_secret:
            raise HttpError(401, "Authentication failed")
        try:
            encoded = cipher.decrypt(authenticator.encrypted_totp_secret.encode()).decode("ascii").upper()
            secret = base64.b32decode(encoded + "=" * (-len(encoded) % 8), casefold=True)
            if len(secret) < 16:
                raise ValueError("Invalid TOTP secret")
        except (InvalidToken, ValueError, UnicodeError):
            raise HttpError(503, "Authenticator verification is unavailable") from None
        current = int(time.time()) // 30
        matched = next((counter for counter in (current, current - 1, current + 1)
                        if counter > authenticator.last_totp_counter
                        and hmac.compare_digest(_code(secret, counter), code)), None)
        if matched is None:
            raise HttpError(401, "Authentication failed")
        authenticator.last_totp_counter = matched
        authenticator.save(update_fields=["last_totp_counter"])
        access.step_up_at = timezone.now()
        access.step_up_method = "password_mfa"
        access.save(update_fields=["step_up_at", "step_up_method"])
        record_event(action="auth.step_up", outcome="success", actor=request.user, tenant=membership.tenant,
                     target_type="AccessSession", target_id=access.id, context={"method": "password_mfa"})
