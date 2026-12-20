from django.db import transaction
from django.utils import timezone
from ninja.errors import HttpError

from apps.academic.services import validate_relationships
from apps.identity.audit import record_event
from apps.student_registry.students import authorize, owned, reason_text
from apps.student_registry.registrations import validate_registration
from apps.tenancy.models import Membership
from .models import Allocation, Assignment, Change, ExamRoom, RoomSession


def _scope(tenant_id, exam_room_id):
    room = owned(ExamRoom, tenant_id, exam_room_id, "examination room", active=True)
    if room.room.tenant_id != tenant_id or room.exam.tenant_id != tenant_id or not room.room.active:
        raise HttpError(422, "Examination room ownership or status is invalid")
    validate_relationships(room.exam, tenant_id)
    assignment = Assignment.objects.filter(tenant_id=tenant_id, exam_room=room, active=True,
        invigilator__tenant_id=tenant_id, invigilator__active=True, invigilator__eligible=True,
        invigilator__membership__tenant_id=tenant_id, invigilator__membership__is_active=True,
        invigilator__membership__user__is_active=True, invigilator__membership__role=Membership.Role.INVIGILATOR).first()
    if not assignment:
        raise HttpError(422, "An active assigned invigilator is required")
    return room, assignment


class AllocationUsabilityError(HttpError):
    def __init__(self, issues):
        super().__init__(409, "One or more allocations are not operationally valid")
        self.issues = issues


def _validate_room_allocations(tenant_id, room):
    # Include inconsistent tenant rows so they cannot be silently overlooked;
    # never expose their identifiers or related data.
    allocations = Allocation.objects.filter(exam_room=room, active=True).select_related("registration")
    issues = []
    foreign_row = False
    for allocation in allocations.order_by("id"):
        if allocation.tenant_id != tenant_id:
            foreign_row = True
            continue
        reg = allocation.registration
        code = None
        if reg.tenant_id != tenant_id or reg.exam_id != room.exam_id:
            code = "registration_scope_invalid"
        elif reg.status != "registered":
            code = "registration_not_active"
        else:
            try:
                _, _, _, eligibility = validate_registration(
                    tenant_id, reg.student_id, reg.exam_id, reg.subject_id, "registered")
                if eligibility.id != reg.eligibility_id:
                    code = "eligibility_relationship_invalid"
            except HttpError:
                code = "registration_or_eligibility_invalid"
        if code:
            issues.append({"allocation_id": str(allocation.id), "code": code})
    if foreign_row:
        issues.append({"code": "room_allocation_ownership_inconsistent"})
    if issues:
        raise AllocationUsabilityError(issues)

def open_session(request, exam_room_id):
    with transaction.atomic():
        member = authorize(request, "attendance.session.open",
            roles={Membership.Role.INVIGILATOR, Membership.Role.EXAM_SUPERVISOR}, write=True)
        room, assignment = _scope(member.tenant_id, exam_room_id)
        if member.role == Membership.Role.INVIGILATOR and assignment.invigilator.membership_id != member.id:
            raise HttpError(403, "Invigilator is not assigned to this room")
        if RoomSession.objects.filter(tenant_id=member.tenant_id, status="open", exam_room__room=room.room,
                exam_room__exam__starts_at__lt=room.exam.ends_at,
                exam_room__exam__ends_at__gt=room.exam.starts_at).exists():
            raise HttpError(409, "The room has an overlapping open session")
        if RoomSession.objects.filter(tenant_id=member.tenant_id, exam_room=room).exists():
            raise HttpError(409, "Session already exists; use the authorized reopening workflow")
        _validate_room_allocations(member.tenant_id, room)
        obj = RoomSession.objects.create(tenant_id=member.tenant_id, exam_room=room, assignment=assignment,
                                          opened_by=request.user, opened_at=timezone.now())
        record_event(action="session.opened", outcome="success", actor=request.user, tenant=member.tenant,
                     target_type="RoomSession", target_id=obj.id,
                     context={"exam_id": str(room.exam_id), "room_id": str(room.room_id),
                              "assignment_id": str(assignment.id)})
        return obj


def close_session(request, session_id, version, reason):
    reason = reason_text(reason)
    with transaction.atomic():
        member = authorize(request, "attendance.session.close",
            roles={Membership.Role.INVIGILATOR, Membership.Role.EXAM_SUPERVISOR}, write=True)
        session = owned(RoomSession, member.tenant_id, session_id, "session")
        room, assignment = _scope(member.tenant_id, session.exam_room_id)
        if session.assignment_id != assignment.id:
            raise HttpError(409, "Assigned invigilator changed")
        if member.role == Membership.Role.INVIGILATOR and assignment.invigilator.membership_id != member.id:
            raise HttpError(403, "Invigilator is not assigned to this room")
        if session.status != "open" or session.version != version:
            raise HttpError(409, "Session is not open or has changed")
        allocations = list(Allocation.objects.filter(tenant_id=member.tenant_id, exam_room=room, active=True)
                           .order_by("id").values("id", "seat", "registration_id"))
        snapshot = {"allocation_count": len(allocations), "unresolved_count": len(allocations),
                    "allocations": [{"id": str(x["id"]), "seat": x["seat"],
                                     "registration_id": str(x["registration_id"])} for x in allocations],
                    "note": "Attendance decisions are not implemented; all allocations are unresolved."}
        session.status = "closed"
        session.closed_by = request.user
        session.closed_at = timezone.now()
        if session.closure_snapshot is None:
            session.closure_snapshot = snapshot
        session.version += 1
        session.save(update_fields=["status", "closed_by", "closed_at", "closure_snapshot", "version", "updated_at"])
        Change.objects.create(tenant_id=member.tenant_id, actor=request.user, kind="session.closed",
            object_id=session.id, reason=reason, before={"status": "open"},
            after={"status": "closed", "closed_at": session.closed_at.isoformat(), "snapshot": snapshot,
                   "version": session.version})
        record_event(action="session.closed", outcome="success", actor=request.user, tenant=member.tenant,
                     target_type="RoomSession", target_id=session.id, reason=reason,
                     context={"allocation_count": len(allocations), "unresolved_count": len(allocations)})
        return session

def require_pre_session(tenant_id, exam_room):
    """Guard allocation or assignment changes until a session lifecycle is complete."""
    if exam_room.tenant_id != tenant_id or exam_room.exam.tenant_id != tenant_id or exam_room.room.tenant_id != tenant_id:
        raise HttpError(422, "Examination room ownership is inconsistent")
    if RoomSession.objects.filter(tenant_id=tenant_id, exam_room=exam_room).exists():
        raise HttpError(409, "Changes after a room session starts require an approved session correction workflow")

def reopen_session(request, session_id, version, reason):
    reason = reason_text(reason)
    with transaction.atomic():
        member = authorize(request, "attendance.session.reopen",
            roles={Membership.Role.EXAM_SUPERVISOR}, write=True)
        session = RoomSession.objects.select_for_update().filter(
            tenant_id=member.tenant_id, id=session_id).first()
        if not session:
            raise HttpError(404, "Session not found")
        room, assignment = _scope(member.tenant_id, session.exam_room_id)
        if session.assignment_id != assignment.id or session.assignment.tenant_id != member.tenant_id:
            raise HttpError(409, "Session assignment is inconsistent or no longer active")
        if session.status != "closed" or session.version != version:
            raise HttpError(409, "Session is not closed or has changed")
        if session.closure_snapshot is None or session.closed_at is None or session.closed_by_id is None:
            raise HttpError(409, "Closure evidence is incomplete")
        if RoomSession.objects.filter(tenant_id=member.tenant_id, status="open", exam_room__room=room.room,
                exam_room__exam__starts_at__lt=room.exam.ends_at,
                exam_room__exam__ends_at__gt=room.exam.starts_at).exclude(id=session.id).exists():
            raise HttpError(409, "The room has an overlapping open session")
        _validate_room_allocations(member.tenant_id, room)
        if not Change.objects.filter(tenant_id=member.tenant_id, object_id=session.id,
                                     kind="session.closed").exists():
            Change.objects.create(tenant_id=member.tenant_id, actor=session.closed_by,
                kind="session.closed", object_id=session.id, reason="",
                before={}, after={"snapshot": session.closure_snapshot,
                    "closed_at": session.closed_at.isoformat(), "historical_reason": "unavailable"})
        session.status = "open"
        session.version += 1
        session.save(update_fields=["status", "version", "updated_at"])
        now = timezone.now()
        Change.objects.create(tenant_id=member.tenant_id, actor=request.user, kind="session.reopened",
            object_id=session.id, reason=reason,
            before={"status": "closed"}, after={"status": "open", "reopened_at": now.isoformat(),
                                                  "version": session.version})
        record_event(action="session.reopened", outcome="success", actor=request.user, tenant=member.tenant,
            target_type="RoomSession", target_id=session.id, reason=reason,
            context={"exam_id": str(room.exam_id), "room_id": str(room.room_id),
                     "assignment_id": str(assignment.id), "version": session.version})
        return session