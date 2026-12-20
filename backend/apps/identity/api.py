from uuid import UUID

from django.views.decorators.csrf import csrf_protect
from ninja import Router, Schema
from pydantic import Field

from apps.tenancy.services import resolve_membership
from .audit import audit_denials
from .grants import issue_grant, revoke_grant
from .sessions import revoke_own_session, sign_in, sign_out
from .totp_service import verify_password_totp
from .webauthn_service import begin_step_up, complete_step_up

router = Router()


class LoginIn(Schema):
    username: str = Field(min_length=1, max_length=150)
    password: str = Field(min_length=1, max_length=1024)
    membership_id: UUID


class TotpIn(Schema):
    password: str = Field(min_length=1, max_length=1024)
    code: str = Field(min_length=6, max_length=6)
    authenticator_id: UUID


class WebAuthnIn(Schema):
    challenge_id: UUID
    credential: dict


class GrantIn(Schema):
    recipient_session_id: UUID
    permission: str = Field(min_length=1, max_length=100)
    exam_id: UUID
    room_id: UUID
    minutes: int
    reason: str = Field(min_length=8, max_length=500)


class ReasonIn(Schema):
    reason: str = Field(min_length=8, max_length=500)


@router.post("/login", auth=None)
@csrf_protect
@audit_denials("auth.login")
def login_view(request, payload: LoginIn):
    membership = sign_in(request, username=payload.username, password=payload.password,
                         membership_id=payload.membership_id)
    return {"tenant_id": str(membership.tenant_id), "role": membership.role,
            "session_id": request.session["attendance_access_session"]}


@router.post("/logout")
@csrf_protect
@audit_denials("auth.logout")
def logout_view(request):
    sign_out(request)
    return {"success": True}


@router.get("/me")
@audit_denials("auth.me")
def current_identity(request):
    membership = resolve_membership(request)
    return {"user_id": str(request.user.pk), "tenant_id": str(membership.tenant_id), "role": membership.role,
            "session_id": request.session["attendance_access_session"]}


@router.post("/sessions/{session_id}/revoke")
@csrf_protect
@audit_denials("auth.session_revoke")
def revoke_session(request, session_id: UUID):
    membership = resolve_membership(request)
    revoke_own_session(request, membership, session_id)
    return {"success": True}


@router.post("/step-up/webauthn/options")
@csrf_protect
@audit_denials("auth.step_up_options")
def webauthn_options(request):
    return begin_step_up(request, resolve_membership(request))


@router.post("/step-up/webauthn/verify")
@csrf_protect
@audit_denials("auth.step_up")
def webauthn_verify(request, payload: WebAuthnIn):
    complete_step_up(request, resolve_membership(request), challenge_id=payload.challenge_id,
                     credential=payload.credential)
    return {"success": True, "maximum_age_seconds": 600}


@router.post("/step-up/password-totp")
@csrf_protect
@audit_denials("auth.step_up")
def totp_verify(request, payload: TotpIn):
    verify_password_totp(request, resolve_membership(request), password=payload.password,
                         code=payload.code, authenticator_id=payload.authenticator_id)
    return {"success": True, "maximum_age_seconds": 600}


@router.post("/emergency-grants")
@csrf_protect
@audit_denials("emergency.issue")
def create_grant(request, payload: GrantIn):
    grant = issue_grant(request, recipient_session_id=payload.recipient_session_id,
                        permission=payload.permission, exam_id=payload.exam_id, room_id=payload.room_id,
                        minutes=payload.minutes, reason=payload.reason)
    return {"id": str(grant.id), "expires_at": grant.expires_at}


@router.post("/emergency-grants/{grant_id}/revoke")
@csrf_protect
@audit_denials("emergency.revoke")
def revoke_grant_view(request, grant_id: UUID, payload: ReasonIn):
    grant = revoke_grant(request, grant_id, payload.reason)
    return {"id": str(grant.id), "revoked": True}
