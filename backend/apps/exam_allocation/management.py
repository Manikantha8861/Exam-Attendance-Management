from django.db import transaction
from ninja.errors import HttpError

from apps.academic import models as academic, services as catalog
from apps.identity.audit import record_event
from apps.identity.step_up import require_forced_assignment
from apps.student_registry.students import ADMIN, authorize, owned, reason_text
from apps.tenancy.models import Membership
from .models import Assignment, Change, ExamRoom, Invigilator, Room


def event(request, member, obj, kind, reason, before, after):
    Change.objects.create(tenant_id=member.tenant_id, actor=request.user, kind=kind,
                          object_id=obj.id, reason=reason, before=before, after=after)
    record_event(action=kind, outcome="success", actor=request.user, tenant=member.tenant,
                 target_type=type(obj).__name__, target_id=obj.id, reason=reason,
                 context={"before": before, "after": after})


def profile(request, membership_id, eligible=True):
    with transaction.atomic():
        member = authorize(request, "invigilators.write", roles=ADMIN, write=True)
        target = owned(Membership, member.tenant_id, membership_id, "membership")
        if target.role != Membership.Role.INVIGILATOR or not target.is_active or not target.user.is_active:
            raise HttpError(422, "Active invigilator membership required")
        obj = Invigilator.objects.create(tenant_id=member.tenant_id, membership=target, eligible=eligible)
        event(request, member, obj, "invigilator.created", "", {}, {"eligible": eligible})
        return obj


def room_create(request, code, name, capacity):
    code, name = code.strip().upper(), name.strip()
    if not code or len(code) > 60 or not name or len(name) > 180 or not 1 <= capacity <= 100000:
        raise HttpError(422, "Invalid room details")
    with transaction.atomic():
        member = authorize(request, "rooms.write", roles=ADMIN, write=True)
        if Room.objects.filter(tenant_id=member.tenant_id, code=code).exists():
            raise HttpError(409, "Room code already exists")
        obj = Room.objects.create(tenant_id=member.tenant_id, code=code, name=name, capacity=capacity)
        event(request, member, obj, "room.created", "", {}, {"code": code, "capacity": capacity})
        return obj


def room_configure(request, exam_id, room_id, capacity):
    with transaction.atomic():
        member = authorize(request, "rooms.write", roles=ADMIN, write=True)
        exam = owned(academic.ExamSession, member.tenant_id, exam_id, "exam", active=True)
        catalog.validate_relationships(exam, member.tenant_id)
        room = owned(Room, member.tenant_id, room_id, "room", active=True)
        if capacity < 1 or capacity > room.capacity:
            raise HttpError(422, "Invalid capacity")
        if ExamRoom.objects.filter(tenant_id=member.tenant_id, room=room, active=True,
            exam__starts_at__lt=exam.ends_at, exam__ends_at__gt=exam.starts_at).exists():
            raise HttpError(409, "Room has an overlapping examination")
        obj = ExamRoom.objects.create(tenant_id=member.tenant_id, exam=exam, room=room, capacity=capacity)
        event(request, member, obj, "room.configured", "", {},
              {"exam_id": str(exam.id), "room_id": str(room.id), "capacity": capacity})
        return obj


def assign(request, exam_room_id, invigilator_id, reason, *, force=False, grant_id=None):
    reason = reason_text(reason)
    with transaction.atomic():
        member = authorize(request, "invigilators.assign", roles=ADMIN, write=True)
        exam_room = owned(ExamRoom, member.tenant_id, exam_room_id, "exam room", active=True)
        if (exam_room.exam.tenant_id != member.tenant_id or exam_room.room.tenant_id != member.tenant_id
                or not exam_room.room.active):
            raise HttpError(422, "Invalid room ownership or status")
        catalog.validate_relationships(exam_room.exam, member.tenant_id)
        from .session_lifecycle import require_pre_session
        require_pre_session(member.tenant_id, exam_room)
        invigilator = owned(Invigilator, member.tenant_id, invigilator_id, "invigilator", active=True)
        target = invigilator.membership
        if (target.tenant_id != member.tenant_id or target.role != Membership.Role.INVIGILATOR
                or not target.is_active or not target.user.is_active or not invigilator.eligible):
            raise HttpError(422, "Invigilator is not eligible")
        current = Assignment.objects.filter(tenant_id=member.tenant_id, exam_room=exam_room, active=True).first()
        conflict = Assignment.objects.filter(tenant_id=member.tenant_id, invigilator=invigilator, active=True,
            exam_room__exam__starts_at__lt=exam_room.exam.ends_at,
            exam_room__exam__ends_at__gt=exam_room.exam.starts_at).exclude(exam_room=exam_room).exists()
        if conflict:
            raise HttpError(409, "Invigilator has an overlapping assignment")
        if current:
            raise HttpError(409, "Assignment replacement is disabled pending approved circumstances and session safeguards")
            if not force:
                raise HttpError(409, "Room already has an assignment")
            require_forced_assignment(request, exam_id=exam_room.exam_id, room_id=exam_room.room_id,
                                      grant_id=grant_id)
            current.active = False
            current.version += 1
            current.save(update_fields=["active", "version", "updated_at"])
            event(request, member, current, "invigilator.assignment_revoked", reason,
                  {"active": True}, {"active": False})
        obj = Assignment.objects.create(tenant_id=member.tenant_id, exam_room=exam_room, invigilator=invigilator)
        event(request, member, obj, "invigilator.assigned", reason, {},
              {"exam_id": str(exam_room.exam_id), "room_id": str(exam_room.room_id),
               "invigilator_id": str(invigilator.id), "forced": bool(current)})
        return obj


def revoke(request, assignment_id, version, reason, *, force=False, grant_id=None):
    reason = reason_text(reason)
    with transaction.atomic():
        member = authorize(request, "invigilators.assign", roles=ADMIN, write=True)
        obj = owned(Assignment, member.tenant_id, assignment_id, "assignment")
        room = obj.exam_room
        if room.tenant_id != member.tenant_id or room.exam.tenant_id != member.tenant_id or room.room.tenant_id != member.tenant_id:
            raise HttpError(422, "Assignment scope is inconsistent")
        if obj.exam_room.allocations.filter(active=True).exists():
            raise HttpError(409, "Assignment revocation is disabled while allocations exist")
        if not obj.active or obj.version != version:
            raise HttpError(409, "Assignment changed")
        raise HttpError(409, "Revocation disabled pending approved circumstances and session safeguards")
        if force:
            require_forced_assignment(request, exam_id=room.exam_id, room_id=room.room_id, grant_id=grant_id)
        obj.active = False
        obj.version += 1
        obj.save(update_fields=["active", "version", "updated_at"])
        event(request, member, obj, "invigilator.assignment_revoked", reason,
              {"active": True}, {"active": False})
        return obj