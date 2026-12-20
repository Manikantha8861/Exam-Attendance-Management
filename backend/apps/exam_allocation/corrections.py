"""Versioned Stage 5 corrections. Mutations are serialized by tenant authorization."""
from django.db import transaction
from ninja.errors import HttpError

from apps.student_registry.students import ADMIN, authorize, owned, reason_text
from .management import event
from .models import Allocation, Assignment, ExamRoom, Invigilator, Room


def update_room(request, room_id, *, name, capacity, active, version, reason):
    reason = reason_text(reason)
    name = name.strip()
    if not name or len(name) > 180 or not 1 <= capacity <= 100000:
        raise HttpError(422, "Invalid room name or capacity")
    with transaction.atomic():
        member = authorize(request, "rooms.write", roles=ADMIN, write=True)
        room = owned(Room, member.tenant_id, room_id, "room")
        if room.version != version:
            raise HttpError(409, "Room changed; reload")
        from .models import RoomSession
        if RoomSession.objects.filter(tenant_id=member.tenant_id, exam_room__room=room).exists():
            raise HttpError(409, "Room changes require a session correction policy")
        configurations = ExamRoom.objects.filter(tenant_id=member.tenant_id, room=room, active=True)
        if configurations.filter(capacity__gt=capacity).exists():
            raise HttpError(409, "Capacity is below an active examination room configuration")
        if not active and configurations.exists():
            raise HttpError(409, "Deactivate examination room configurations first")
        before = {"name": room.name, "capacity": room.capacity, "active": room.active}
        room.name, room.capacity, room.active = name, capacity, active
        room.version += 1
        room.save(update_fields=["name", "capacity", "active", "version", "updated_at"])
        event(request, member, room, "room.corrected", reason, before,
              {"name": name, "capacity": capacity, "active": active})
        return room


def update_exam_room(request, exam_room_id, *, capacity, active, version, reason):
    reason = reason_text(reason)
    with transaction.atomic():
        member = authorize(request, "rooms.write", roles=ADMIN, write=True)
        config = owned(ExamRoom, member.tenant_id, exam_room_id, "exam room")
        if config.exam.tenant_id != member.tenant_id or config.room.tenant_id != member.tenant_id:
            raise HttpError(409, "Examination room ownership is inconsistent")
        if config.version != version:
            raise HttpError(409, "Examination room changed; reload")
        from .session_lifecycle import require_pre_session
        require_pre_session(member.tenant_id, config)
        if not 1 <= capacity <= config.room.capacity:
            raise HttpError(422, "Invalid examination room capacity")
        allocations = Allocation.objects.filter(tenant_id=member.tenant_id, exam_room=config, active=True)
        assignments = Assignment.objects.filter(tenant_id=member.tenant_id, exam_room=config, active=True)
        if allocations.filter(seat__gt=capacity).exists() or allocations.count() > capacity:
            raise HttpError(409, "Capacity is below an allocated seat or count")
        if not active and (allocations.exists() or assignments.exists()):
            raise HttpError(409, "Active assignments or allocations exist")
        if active:
            if not config.room.active or not config.exam.is_active:
                raise HttpError(422, "Room and examination must be active")
            if ExamRoom.objects.filter(tenant_id=member.tenant_id, room=config.room, active=True,
                    exam__starts_at__lt=config.exam.ends_at, exam__ends_at__gt=config.exam.starts_at).exclude(
                    id=config.id).exists():
                raise HttpError(409, "Room has an overlapping examination")
        before = {"capacity": config.capacity, "active": config.active}
        config.capacity, config.active = capacity, active
        config.version += 1
        config.save(update_fields=["capacity", "active", "version", "updated_at"])
        event(request, member, config, "exam_room.corrected", reason, before,
              {"capacity": capacity, "active": active})
        return config


def update_profile(request, profile_id, *, active, eligible, version, reason):
    reason = reason_text(reason)
    with transaction.atomic():
        member = authorize(request, "invigilators.write", roles=ADMIN, write=True)
        profile = owned(Invigilator, member.tenant_id, profile_id, "invigilator")
        if profile.membership.tenant_id != member.tenant_id or profile.version != version:
            raise HttpError(409, "Invigilator changed or ownership is inconsistent")
        if (not active or not eligible) and Assignment.objects.filter(
                tenant_id=member.tenant_id, invigilator=profile, active=True).exists():
            raise HttpError(409, "Active assignments must be resolved first")
        if active and (not profile.membership.is_active or not profile.membership.user.is_active
                       or profile.membership.role != "invigilator"):
            raise HttpError(422, "Active invigilator membership required")
        before = {"active": profile.active, "eligible": profile.eligible}
        profile.active, profile.eligible = active, eligible
        profile.version += 1
        profile.save(update_fields=["active", "eligible", "version", "updated_at"])
        event(request, member, profile, "invigilator.corrected", reason, before,
              {"active": active, "eligible": eligible})
        return profile