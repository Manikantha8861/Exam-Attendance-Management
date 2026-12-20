import base64
import json
from datetime import timedelta
from urllib.parse import urlsplit

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from ninja.errors import HttpError
from webauthn import generate_authentication_options, options_to_json, verify_authentication_response
from webauthn.helpers.structs import PublicKeyCredentialDescriptor, UserVerificationRequirement

from apps.tenancy.services import resolve_membership
from .audit import record_event
from .models import Authenticator, WebAuthnChallenge
from .sessions import active_session_for_request
from .throttle import check_attempt


def configured_relying_party():
    rp_id = settings.ATTENDANCE_WEBAUTHN_RP_ID
    origin = settings.ATTENDANCE_WEBAUTHN_ORIGIN
    parsed = urlsplit(origin)
    local = (settings.APP_ENV == "development" and parsed.scheme == "http"
             and parsed.hostname == "localhost" and rp_id == "localhost")
    if (not rp_id or not parsed.hostname or parsed.username or parsed.password
            or parsed.path not in ("", "/") or parsed.query or parsed.fragment
            or (parsed.scheme != "https" and not local)
            or not (parsed.hostname == rp_id or parsed.hostname.endswith("." + rp_id))):
        raise HttpError(503, "WebAuthn relying party is not configured")
    return rp_id, origin.rstrip("/")


def begin_step_up(request, membership):
    rp_id, _ = configured_relying_party()
    check_attempt(request, purpose="webauthn_begin", identifier=str(request.user.pk))
    credentials = list(Authenticator.objects.filter(
        user=request.user, kind=Authenticator.Kind.WEBAUTHN,
        verified_at__isnull=False, revoked_at__isnull=True,
    ))
    credentials = [item for item in credentials if item.credential_id and item.public_key]
    if not credentials:
        raise HttpError(409, "No verified passkey is enrolled")
    options = generate_authentication_options(
        rp_id=rp_id,
        allow_credentials=[PublicKeyCredentialDescriptor(id=bytes(item.credential_id)) for item in credentials],
        user_verification=UserVerificationRequirement.REQUIRED,
    )
    with transaction.atomic():
        membership = resolve_membership(request, lock=True)
        access = active_session_for_request(request, membership.tenant_id, lock=True)
        WebAuthnChallenge.objects.filter(session=access, consumed_at__isnull=True).update(consumed_at=timezone.now())
        challenge = WebAuthnChallenge.objects.create(
            session=access, challenge=options.challenge, expires_at=timezone.now() + timedelta(minutes=2),
        )
    return {"challenge_id": str(challenge.id), "options": json.loads(options_to_json(options))}


def complete_step_up(request, membership, *, challenge_id, credential):
    rp_id, origin = configured_relying_party()
    check_attempt(request, purpose="webauthn_verify", identifier=str(request.user.pk))
    valid = False
    with transaction.atomic():
        membership = resolve_membership(request, lock=True)
        access = active_session_for_request(request, membership.tenant_id, lock=True)
        challenge = WebAuthnChallenge.objects.select_for_update().filter(
            id=challenge_id, session=access, consumed_at__isnull=True, expires_at__gt=timezone.now(),
        ).first()
        if not challenge:
            raise HttpError(401, "Invalid or expired challenge")
        challenge.consumed_at = timezone.now()
        challenge.save(update_fields=["consumed_at"])
        try:
            raw = credential.get("rawId") or credential.get("id", "")
            credential_id = base64.b64decode(raw + "=" * (-len(raw) % 4), altchars=b"-_", validate=True)
        except (ValueError, TypeError):
            credential_id = None
        authenticator = None
        if credential_id:
            authenticator = Authenticator.objects.select_for_update().filter(
                user=request.user, kind=Authenticator.Kind.WEBAUTHN, credential_id=credential_id,
                verified_at__isnull=False, revoked_at__isnull=True,
            ).first()
        if authenticator and authenticator.public_key:
            try:
                result = verify_authentication_response(
                    credential=credential, expected_challenge=bytes(challenge.challenge),
                    expected_rp_id=rp_id, expected_origin=origin,
                    credential_public_key=bytes(authenticator.public_key),
                    credential_current_sign_count=authenticator.sign_count,
                    require_user_verification=True,
                )
            except Exception:
                # Invalid protocol responses consume the challenge. Never log the credential.
                result = None
            if result is not None:
                authenticator.sign_count = result.new_sign_count
                authenticator.save(update_fields=["sign_count"])
                valid = True
        if valid:
            access.step_up_at = timezone.now()
            access.step_up_method = "webauthn"
            access.save(update_fields=["step_up_at", "step_up_method"])
            record_event(action="auth.step_up", outcome="success", actor=request.user,
                         tenant=membership.tenant, target_type="AccessSession", target_id=access.id,
                         context={"method": "webauthn"})
    if not valid:
        raise HttpError(401, "Passkey verification failed")
