from uuid import UUID

from ninja.errors import HttpError

from .models import Membership, Tenant


def resolve_membership(request, *, lock=False):
    """Resolve the server-bound session tenant without a fallback."""
    from apps.identity.sessions import active_session_for_request

    user = request.user
    if not user.is_authenticated or not user.is_active:
        raise HttpError(401, "Authentication required")
    try:
        tenant_id = UUID(str(request.session.get("attendance_tenant_id")))
    except (ValueError, TypeError, AttributeError):
        raise HttpError(403, "An authorized tenant must be selected") from None
    header = request.headers.get("X-Tenant-Id")
    if header:
        try:
            header_id = UUID(header)
        except (ValueError, TypeError, AttributeError):
            raise HttpError(400, "Invalid tenant header") from None
        if header_id != tenant_id:
            raise HttpError(403, "Conflicting tenant context")
    if lock:
        from django.contrib.auth import get_user_model

        # Serialize sensitive mutations and policy changes for this tenant.
        if not Tenant.objects.select_for_update(no_key=True).filter(id=tenant_id, is_active=True).first():
            raise HttpError(403, "Active tenant required")
        if not get_user_model().objects.select_for_update(no_key=True).filter(pk=user.pk, is_active=True).first():
            raise HttpError(401, "Authentication required")
    query = Membership.objects.select_related("tenant", "user")
    if lock:
        query = query.select_for_update(of=("self",))
    membership = query.filter(tenant_id=tenant_id, user=user, user__is_active=True,
                              is_active=True, tenant__is_active=True).first()
    if membership is None:
        raise HttpError(403, "Active tenant membership required")
    active_session_for_request(request, tenant_id, lock=lock)
    return membership


def require_permission(request, permission, *, eligible_roles, lock=False):
    membership = resolve_membership(request, lock=lock)
    if (membership.role not in eligible_roles or not isinstance(membership.permissions, list)
            or permission not in membership.permissions):
        raise HttpError(403, "Permission required")
    return membership
