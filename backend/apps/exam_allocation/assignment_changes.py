"""Transaction-time authorization for approved Stage 5 changes."""
import hashlib
import json
from django.db import transaction
from ninja.errors import HttpError

from apps.academic.services import validate_relationships
from apps.identity.audit import record_event
from apps.identity.step_up import require_forced_assignment
from apps.student_registry.students import authorize, owned, reason_text
from apps.tenancy.models import Membership
from .models import Assignment, Change, Confirmation, ExamRoom, Invigilator, RoomSession


def retry(member, request, key, data):
    digest = hashlib.sha256(json.dumps(data, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    prior = Confirmation.objects.filter(tenant_id=member.tenant_id, key=key).first()
    if prior:
        if prior.actor_id != request.user.pk or prior.digest != digest:
            raise HttpError(409, 'Idempotency key conflicts with another operation')
        return digest, owned(Assignment, member.tenant_id, prior.result['assignment_id'], 'assignment')
    return digest, None


def scope(tenant_id, exam_room_id):
    room = owned(ExamRoom, tenant_id, exam_room_id, "exam room", active=True)
    if room.exam.tenant_id != tenant_id or room.room.tenant_id != tenant_id or not room.room.active:
        raise HttpError(409, "Examination room is unavailable")
    validate_relationships(room.exam, tenant_id)
    sessions = list(RoomSession.objects.select_for_update().filter(tenant_id=tenant_id, exam_room=room).order_by("-created_at")[:2])
    if len(sessions) > 1:
        raise HttpError(409, "Session history requires review")
    return room, sessions[0] if sessions else None


def replace(request, exam_room_id, invigilator_id, version, reason, key, grant_id=None):
    reason = reason_text(reason)
    with transaction.atomic():
        member = authorize(request, "invigilators.assign", roles={Membership.Role.EXAM_SUPERVISOR}, write=True)
        digest, previous = retry(member, request, key, {"operation": "replace", "room": str(exam_room_id),
            "invigilator": str(invigilator_id), "version": version, "reason": reason, "grant": str(grant_id)})
        if previous:
            return previous
        room, session = scope(member.tenant_id, exam_room_id)
        current = Assignment.objects.select_for_update().filter(
            tenant_id=member.tenant_id, exam_room=room, active=True).first()
        if not current or current.version != version:
            raise HttpError(409, "Assignment changed; reload")
        if current.invigilator.tenant_id != member.tenant_id or current.invigilator.membership.tenant_id != member.tenant_id:
            raise HttpError(409, "Assignment ownership is inconsistent")
        if session and session.status == "closed":
            raise HttpError(409, "Assignment changes are not permitted after closure")
        if session:
            # Until grant issuance and assignment/session reassociation are integrated, fail closed.
            raise HttpError(409, "Emergency replacement is unavailable until grant and session integration is complete")
        target = owned(Invigilator, member.tenant_id, invigilator_id, "invigilator", active=True)
        membership = target.membership
        if (membership.tenant_id != member.tenant_id or not target.eligible or not membership.is_active
                or not membership.user.is_active or membership.role != Membership.Role.INVIGILATOR):
            raise HttpError(422, "Invigilator is unavailable")
        if current.invigilator_id == target.id:
            raise HttpError(409, "Invigilator is already assigned")
        if Assignment.objects.filter(tenant_id=member.tenant_id, invigilator=target, active=True,
                exam_room__exam__starts_at__lt=room.exam.ends_at,
                exam_room__exam__ends_at__gt=room.exam.starts_at).exclude(id=current.id).exists():
            raise HttpError(409, "Invigilator has an overlapping assignment")
        require_forced_assignment(request, exam_id=room.exam_id, room_id=room.room_id)
        before = {"assignment_id": str(current.id), "invigilator_id": str(current.invigilator_id), "active": True}
        current.active = False
        current.version += 1
        current.save(update_fields=["active", "version", "updated_at"])
        new = Assignment.objects.create(tenant_id=member.tenant_id, exam_room=room, invigilator=target,
                                        version=current.version)
        after = {"assignment_id": str(new.id), "invigilator_id": str(target.id), "active": True}
        for obj in (current, new):
            Change.objects.create(tenant_id=member.tenant_id, actor=request.user, kind="assignment.replaced",
                                  object_id=obj.id, reason=reason, before=before, after=after)
        record_event(action="assignment.replaced", outcome="success", actor=request.user, tenant=member.tenant,
                     target_type="Assignment", target_id=current.id, reason=reason, context={"before": before, "after": after})
        Confirmation.objects.create(tenant_id=member.tenant_id, actor=request.user, key=key,
                                    digest=digest, result={"assignment_id": str(new.id)})
        return new


def revoke(request, assignment_id, version, reason, key, grant_id=None):
    reason = reason_text(reason)
    with transaction.atomic():
        member = authorize(request, "invigilators.assign", roles={Membership.Role.EXAM_SUPERVISOR}, write=True)
        digest, previous = retry(member, request, key, {"operation": "revoke", "assignment": str(assignment_id),
            "version": version, "reason": reason, "grant": str(grant_id)})
        if previous:
            return previous
        obj = Assignment.objects.select_for_update().filter(tenant_id=member.tenant_id, id=assignment_id).first()
        if not obj or not obj.active or obj.version != version:
            raise HttpError(409, "Assignment unavailable or changed")
        room, session = scope(member.tenant_id, obj.exam_room_id)
        if obj.invigilator.tenant_id != member.tenant_id or obj.invigilator.membership.tenant_id != member.tenant_id:
            raise HttpError(409, "Assignment ownership is inconsistent")
        if session and session.status == "closed":
            raise HttpError(409, "Assignment changes are not permitted after closure")
        if session:
            raise HttpError(409, "Emergency revocation is unavailable until grant and session integration is complete")
        require_forced_assignment(request, exam_id=room.exam_id, room_id=room.room_id)
        before = {"assignment_id": str(obj.id), "invigilator_id": str(obj.invigilator_id), "active": True}
        obj.active = False
        obj.version += 1
        obj.save(update_fields=["active", "version", "updated_at"])
        after = {**before, "active": False}
        Change.objects.create(tenant_id=member.tenant_id, actor=request.user, kind="assignment.revoked",
                              object_id=obj.id, reason=reason, before=before, after=after)
        record_event(action="assignment.revoked", outcome="success", actor=request.user, tenant=member.tenant,
                     target_type="Assignment", target_id=obj.id, reason=reason, context={"before": before, "after": after})
        Confirmation.objects.create(tenant_id=member.tenant_id, actor=request.user, key=key,
                                    digest=digest, result={"assignment_id": str(obj.id)})
        return obj
