from functools import wraps
from uuid import UUID

from django.db import connection, transaction
from ninja.errors import HttpError

from apps.tenancy.models import Membership
from .models import AuditEvent


def record_event(*, action, outcome, actor=None, tenant=None, grant=None,
                 target_type="", target_id="", reason="", context=None):
    if not connection.in_atomic_block:
        raise RuntimeError("Required audit events must be written in the business transaction")
    if outcome not in {"success", "denied", "conflict"}:
        raise ValueError("Unsupported audit outcome")
    return AuditEvent.objects.create(
        action=action, outcome=outcome, actor=actor, tenant=tenant, grant=grant,
        target_type=target_type[:80], target_id=str(target_id)[:100],
        reason=reason[:500], context=context or {},
    )


def audit_denials(action):
    """Record handler-level denials after any failed transaction has rolled back."""
    def decorate(function):
        @wraps(function)
        def wrapped(request, *args, **kwargs):
            try:
                return function(request, *args, **kwargs)
            except HttpError as exc:
                actor = request.user if request.user.is_authenticated else None
                tenant = None
                selected = request.session.get("attendance_tenant_id")
                if actor and selected:
                    try:
                        tenant = Membership.objects.select_related("tenant").filter(
                            user=actor, tenant_id=UUID(str(selected)), is_active=True, tenant__is_active=True,
                        ).first()
                    except (ValueError, TypeError):
                        tenant = None
                with transaction.atomic():
                    record_event(action=action, outcome="conflict" if exc.status_code == 409 else "denied", actor=actor,
                                 tenant=tenant.tenant if tenant else None,
                                 context={"http_status": exc.status_code})
                raise
        return wrapped
    return decorate
