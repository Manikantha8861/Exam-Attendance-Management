"""Scoped audit records for denied Stage 5 mutations."""
from functools import wraps
from uuid import UUID

from django.db import transaction
from ninja.errors import HttpError

from apps.identity.audit import record_event
from apps.tenancy.models import Membership
from .models import Allocation, Assignment, ExamRoom


def denied_change(action, target):
    def decorate(func):
        @wraps(func)
        def wrapped(request, *args, **kwargs):
            try:
                return func(request, *args, **kwargs)
            except HttpError as exc:
                actor = request.user if request.user.is_authenticated else None
                membership = None
                if actor:
                    try:
                        tenant_id = UUID(str(request.session.get("attendance_tenant_id")))
                        membership = Membership.objects.select_related("tenant").filter(
                            tenant_id=tenant_id, user=actor, is_active=True, tenant__is_active=True).first()
                    except (ValueError, TypeError, AttributeError):
                        pass
                payload = kwargs.get("payload")
                target_id = kwargs.get("assignment_id") or kwargs.get("allocation_id")
                room_id = getattr(payload, "exam_room_id", None)
                reason = getattr(payload, "reason", "")
                if not isinstance(reason, str):
                    reason = ""
                # Never record controls or multiline text from an untrusted request.
                reason = "".join(c for c in reason if c.isprintable())[:500]
                context = {"http_status": exc.status_code}
                obj = None
                if membership:
                    model = {"Assignment": Assignment, "Allocation": Allocation, "ExamRoom": ExamRoom}[target]
                    selected = target_id if target_id else room_id
                    if selected:
                        obj = model.objects.filter(id=selected, tenant_id=membership.tenant_id).first()
                    if obj:
                        room = obj if target == "ExamRoom" else obj.exam_room
                        if room.tenant_id == membership.tenant_id and room.exam.tenant_id == membership.tenant_id and room.room.tenant_id == membership.tenant_id:
                            context.update({"exam_id": str(room.exam_id), "room_id": str(room.room_id)})
                            session = room.sessions.filter(tenant_id=membership.tenant_id).order_by("-created_at").first()
                            if session:
                                context["session_id"] = str(session.id)
                        else:
                            obj = None
                with transaction.atomic():
                    record_event(action=action, outcome="conflict" if exc.status_code == 409 else "denied",
                                 actor=actor, tenant=membership.tenant if membership else None,
                                 target_type=target if obj else "", target_id=obj.id if obj else "",
                                 reason=reason if obj else "", context=context)
                raise
        return wrapped
    return decorate