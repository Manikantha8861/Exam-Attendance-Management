from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.module_loading import import_string
from ninja.errors import HttpError

from apps.tenancy.models import Membership
from apps.tenancy.services import require_permission, resolve_membership
from .audit import record_event
from .models import AccessSession, EmergencyGrant
from .sessions import active_session_for_request
from .step_up import MAX_EMERGENCY_SECONDS, require_recent_step_up

# Extend only with an explicitly reviewed operation contract.
TARGET_ROLES = {
    "attendance.force_invigilator_assignment": {
        Membership.Role.EXAM_ADMIN, Membership.Role.EXAM_SUPERVISOR,
    },
}


def _validate_scope(tenant_id, exam_id, room_id):
    path = settings.ATTENDANCE_SCOPE_VALIDATOR
    if not path:
        raise HttpError(503, "Authoritative exam and room validation is not configured")
    validator = import_string(path)
    if validator(tenant_id=tenant_id, exam_id=exam_id, room_id=room_id) is not True:
        raise HttpError(403, "Invalid examination or room scope")


def _require_manager(request):
    roles = set(settings.ATTENDANCE_EMERGENCY_APPROVER_ROLES)
    if not roles:
        raise HttpError(403, "Emergency grant approvers are not configured")
    membership = require_permission(request, "attendance.emergency_grant.manage",
                                    eligible_roles=roles, lock=True)
    require_recent_step_up(request, membership, lock=True)
    return membership


def issue_grant(request, *, recipient_session_id, permission, exam_id, room_id, minutes, reason):
    reason = reason.strip()
    if not 1 <= minutes <= MAX_EMERGENCY_SECONDS // 60 or not 8 <= len(reason) <= 500:
        raise HttpError(400, "A valid duration and reason are required")
    if permission not in TARGET_ROLES:
        raise HttpError(403, "Unsupported emergency permission")
    with transaction.atomic():
        # Lock the two session rows in a consistent order before issuing a grant.
        membership = resolve_membership(request, lock=True)
        actor_session = active_session_for_request(request, membership.tenant_id)
        list(AccessSession.objects.select_for_update().filter(
            id__in=[actor_session.id, recipient_session_id], tenant_id=membership.tenant_id,
        ).order_by("id"))
        membership = _require_manager(request)
        target = AccessSession.objects.select_related("user", "tenant").filter(
            id=recipient_session_id, tenant_id=membership.tenant_id,
            user__is_active=True, revoked_at__isnull=True, expires_at__gt=timezone.now(),
        ).first()
        if not target or target.user_id == request.user.pk:
            raise HttpError(403, "Invalid recipient session")
        recipient = Membership.objects.select_for_update(of=("self",)).filter(
            tenant_id=membership.tenant_id, user_id=target.user_id, is_active=True,
        ).first()
        if (not recipient or recipient.role not in TARGET_ROLES[permission]
                or not isinstance(recipient.permissions, list) or permission not in recipient.permissions):
            raise HttpError(403, "Recipient lacks the operation permission")
        _validate_scope(membership.tenant_id, exam_id, room_id)
        grant = EmergencyGrant.objects.create(
            tenant=membership.tenant, recipient_session=target, issued_by=request.user,
            permission=permission, exam_id=exam_id, room_id=room_id, reason=reason,
            expires_at=min(timezone.now() + timedelta(minutes=minutes), target.expires_at),
        )
        record_event(action="emergency.issued", outcome="success", actor=request.user,
                     tenant=membership.tenant, grant=grant, target_type="EmergencyGrant",
                     target_id=grant.id, reason=reason,
                     context={"permission": permission, "exam_id": str(exam_id),
                              "room_id": str(room_id), "recipient_session_id": str(target.id),
                              "expires_at": grant.expires_at.isoformat()})
        return grant


def revoke_grant(request, grant_id, reason):
    reason = reason.strip()
    if not 8 <= len(reason) <= 500:
        raise HttpError(400, "A reason is required")
    with transaction.atomic():
        membership = _require_manager(request)
        grant = EmergencyGrant.objects.select_for_update().filter(
            id=grant_id, tenant_id=membership.tenant_id,
        ).first()
        if not grant:
            raise HttpError(404, "Grant not found")
        if grant.revoked_at:
            return grant
        grant.revoked_at = timezone.now()
        grant.revoked_by = request.user
        grant.save(update_fields=["revoked_at", "revoked_by"])
        record_event(action="emergency.revoked", outcome="success", actor=request.user,
                     tenant=membership.tenant, grant=grant, target_type="EmergencyGrant",
                     target_id=grant.id, reason=reason)
        return grant


def require_emergency_grant(request, *, grant_id, permission, exam_id, room_id):
    """Call inside the same atomic transaction as the protected mutation."""
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError("Emergency authorization requires an atomic transaction")
    if permission not in TARGET_ROLES:
        raise HttpError(403, "Unsupported emergency permission")
    membership = require_permission(request, permission, eligible_roles=TARGET_ROLES[permission], lock=True)
    access = require_recent_step_up(request, membership, lock=True)
    grant = EmergencyGrant.objects.select_for_update().filter(
        id=grant_id, tenant_id=membership.tenant_id, recipient_session=access,
        permission=permission, exam_id=exam_id, room_id=room_id,
        revoked_at__isnull=True, expires_at__gt=timezone.now(),
    ).first()
    if not grant:
        raise HttpError(403, "A current scoped emergency grant is required")
    _validate_scope(membership.tenant_id, exam_id, room_id)
    record_event(action="emergency.used", outcome="success", actor=request.user,
                 tenant=membership.tenant, grant=grant, target_type="EmergencyGrant", target_id=grant.id,
                 context={"permission": permission, "exam_id": str(exam_id), "room_id": str(room_id)})
    return membership, grant
