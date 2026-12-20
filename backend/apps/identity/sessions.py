from datetime import timedelta
from uuid import UUID

from django.contrib.auth import authenticate, login, logout
from django.db import transaction
from django.utils import timezone
from ninja.errors import HttpError

from apps.tenancy.models import Membership
from .audit import record_event
from .models import AccessSession, EmergencyGrant
from .throttle import check_attempt

# Absolute session lifetime; Django's session cookie has the same expiry.
SESSION_SECONDS = 30 * 60


def active_session_for_request(request, tenant_id, *, lock=False):
    if not request.user.is_authenticated or not request.user.is_active:
        raise HttpError(401, "Authentication required")
    try:
        session_id = UUID(str(request.session.get("attendance_access_session")))
    except (ValueError, TypeError, AttributeError):
        raise HttpError(401, "Session is invalid") from None
    query = AccessSession.objects
    if lock:
        if not transaction.get_connection().in_atomic_block:
            raise RuntimeError("Session locking requires an atomic transaction")
        query = query.select_for_update(of=("self",))
    session = query.filter(id=session_id, user=request.user, tenant_id=tenant_id,
                           tenant__is_active=True, user__is_active=True, revoked_at__isnull=True,
                           expires_at__gt=timezone.now()).first()
    if not session:
        raise HttpError(401, "Session expired or revoked")
    return session


def sign_in(request, *, username, password, membership_id):
    if request.user.is_authenticated:
        raise HttpError(409, "Sign out before starting another session")
    check_attempt(request, purpose="login", identifier=username)
    user = authenticate(request, username=username, password=password)
    if not user or not user.is_active:
        raise HttpError(401, "Invalid credentials or membership")
    membership = Membership.objects.select_related("tenant").filter(
        id=membership_id, user=user, is_active=True, tenant__is_active=True,
    ).first()
    if not membership:
        raise HttpError(401, "Invalid credentials or membership")
    header = request.headers.get("X-Tenant-Id")
    if header and header != str(membership.tenant_id):
        raise HttpError(403, "Conflicting tenant context")
    with transaction.atomic():
        # Follow the same tenant/user/membership lock order as privileged operations.
        from apps.tenancy.models import Tenant

        if not Tenant.objects.select_for_update(no_key=True).filter(id=membership.tenant_id, is_active=True).first():
            raise HttpError(401, "Invalid credentials or membership")
        if not type(user).objects.select_for_update(no_key=True).filter(pk=user.pk, is_active=True).first():
            raise HttpError(401, "Invalid credentials or membership")
        membership = Membership.objects.select_for_update(of=("self",)).select_related("tenant", "user").filter(
            id=membership.id, user_id=user.pk, user__is_active=True,
            is_active=True, tenant__is_active=True,
        ).first()
        if not membership:
            raise HttpError(401, "Invalid credentials or membership")
        access = AccessSession.objects.create(
            user=user, tenant=membership.tenant,
            expires_at=timezone.now() + timedelta(seconds=SESSION_SECONDS),
        )
        login(request, user)
        request.session["attendance_tenant_id"] = str(membership.tenant_id)
        request.session["attendance_access_session"] = str(access.id)
        request.session.set_expiry(SESSION_SECONDS)
        record_event(action="auth.login", outcome="success", actor=user, tenant=membership.tenant,
                     target_type="AccessSession", target_id=access.id)
    return membership


def revoke_access_session(access, *, actor, reason):
    """Caller holds the session row lock inside an atomic transaction."""
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError("Session revocation requires an atomic transaction")
    if access.revoked_at:
        return
    now = timezone.now()
    access.revoked_at = now
    access.revoked_reason = reason
    access.step_up_at = None
    access.step_up_method = ""
    access.save(update_fields=["revoked_at", "revoked_reason", "step_up_at", "step_up_method"])
    grants = EmergencyGrant.objects.select_for_update().filter(
        recipient_session=access, revoked_at__isnull=True,
    )
    for grant in grants:
        grant.revoked_at = now
        grant.revoked_by = actor
        grant.save(update_fields=["revoked_at", "revoked_by"])
        record_event(action="emergency.revoked_with_session", outcome="success", actor=actor,
                     tenant=access.tenant, grant=grant, target_type="EmergencyGrant", target_id=grant.id)
    record_event(action="auth.session_revoked", outcome="success", actor=actor, tenant=access.tenant,
                 target_type="AccessSession", target_id=access.id, reason=reason)


def sign_out(request):
    user = request.user
    try:
        if user.is_authenticated:
            raw_id = request.session.get("attendance_access_session")
            try:
                session_id = UUID(str(raw_id))
            except (ValueError, TypeError, AttributeError):
                session_id = None
            if session_id:
                with transaction.atomic():
                    access = AccessSession.objects.select_for_update(of=("self",)).select_related("tenant").filter(
                        id=session_id, user=user,
                    ).first()
                    if access:
                        revoke_access_session(access, actor=user, reason="logout")
    finally:
        logout(request)


def revoke_own_session(request, membership, session_id):
    from apps.tenancy.services import resolve_membership
    from .step_up import require_recent_step_up

    with transaction.atomic():
        membership = resolve_membership(request, lock=True)
        require_recent_step_up(request, membership, lock=True)
        access = AccessSession.objects.select_for_update(of=("self",)).select_related("tenant").filter(
            id=session_id, user=request.user, tenant_id=membership.tenant_id,
        ).first()
        if not access:
            raise HttpError(404, "Session not found")
        revoke_access_session(access, actor=request.user, reason="user_revocation")
