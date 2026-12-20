from datetime import timedelta

from django.utils import timezone
from ninja.errors import HttpError

from .sessions import active_session_for_request

MAX_AUTH_AGE_SECONDS = 10 * 60
MAX_EMERGENCY_SECONDS = 30 * 60
VERIFIED_FACTORS = frozenset({"webauthn", "password_mfa"})


def require_recent_step_up(request, membership, *, lock=False):
    access = active_session_for_request(request, membership.tenant_id, lock=lock)
    now = timezone.now()
    if (not access.step_up_at or access.step_up_method not in VERIFIED_FACTORS
            or not timedelta(0) <= now - access.step_up_at <= timedelta(seconds=MAX_AUTH_AGE_SECONDS)):
        raise HttpError(428, "Recent step-up authentication required")
    return access


def require_forced_assignment(request, *, exam_id, room_id, grant_id=None):
    from apps.tenancy.models import Membership
    from apps.tenancy.services import require_permission
    from .grants import require_emergency_grant

    # Caller must hold the business mutation transaction and validate the actual
    # exam/room/assignment and mandatory reason before making any changes.
    from django.db import connection

    if not connection.in_atomic_block:
        raise RuntimeError("Forced assignment requires an atomic transaction")
    if grant_id is not None:
        return require_emergency_grant(
            request, grant_id=grant_id, permission="attendance.force_invigilator_assignment",
            exam_id=exam_id, room_id=room_id,
        )[0]
    membership = require_permission(
        request, "attendance.force_invigilator_assignment",
        eligible_roles={Membership.Role.EXAM_ADMIN, Membership.Role.EXAM_SUPERVISOR}, lock=True,
    )
    require_recent_step_up(request, membership, lock=True)
    return membership
