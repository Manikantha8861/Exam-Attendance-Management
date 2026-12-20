"""Authorized allocation changes with immutable history and retry keys."""
import hashlib
import json

from django.db import transaction
from ninja.errors import HttpError

from apps.academic.services import validate_relationships
from apps.identity.audit import record_event
from apps.student_registry.registrations import validate_registration
from apps.student_registry.students import authorize, owned, reason_text
from apps.tenancy.models import Membership
from .assignment_changes import scope
from .models import Allocation, Assignment, Change, Confirmation, ExamRoom


def _prepare(request, allocation_id, version, reason, evidence, key, details):
    reason = reason_text(reason)
    if not isinstance(evidence, str) or not 8 <= len(evidence.strip()) <= 500:
        raise HttpError(422, "Supporting evidence reference must be 8–500 characters")
    # Resolve and lock tenant and actor before loading any object.
    member = authorize(request, "allocations.correct",
        roles={Membership.Role.EXAM_ADMIN, Membership.Role.EXAM_SUPERVISOR, Membership.Role.CORRECTION_OFFICER},
        write=True)
    digest = hashlib.sha256(json.dumps(details, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    prior = Confirmation.objects.filter(tenant_id=member.tenant_id, key=key).first()
    if prior:
        if prior.actor_id != request.user.pk or prior.digest != digest:
            raise HttpError(409, "Idempotency key conflicts with another operation")
        return member, None, None, prior.result, digest
    old = Allocation.objects.select_for_update().filter(id=allocation_id, tenant_id=member.tenant_id).first()
    if not old or not old.active or old.version != version:
        raise HttpError(409, "Allocation unavailable or changed")
    room, session = scope(member.tenant_id, old.exam_room_id)
    reg = old.registration
    if (reg.tenant_id != member.tenant_id or reg.exam_id != room.exam_id
            or reg.student.tenant_id != member.tenant_id or reg.subject.tenant_id != member.tenant_id
            or reg.eligibility.tenant_id != member.tenant_id
            or reg.eligibility.student_id != reg.student_id or reg.eligibility.subject_id != reg.subject_id
            or reg.eligibility.exam_id != reg.exam_id):
        raise HttpError(409, "Allocation relationships are inconsistent")
    if hasattr(old, "physical_scans") and old.physical_scans.exists():
        raise HttpError(409, "An associated booklet requires the controlled QR workflow")
    if session and session.status == "open":
        raise HttpError(409, "Allocation changes are disabled during an open session")
    if session:
        if session.status != "closed" or session.closure_snapshot is None:
            raise HttpError(409, "Session closure evidence is unavailable")
        authorize(request, "allocations.correct.closed",
            roles={Membership.Role.EXAM_SUPERVISOR, Membership.Role.CORRECTION_OFFICER}, write=True)
    elif member.role != Membership.Role.EXAM_ADMIN:
        raise HttpError(403, "Allocation administrator required")
    return member, old, room, None, digest


def change(request, allocation_id, *, version, reason, evidence, key, exam_room_id=None, seat=None):
    details = {"operation": "correct" if exam_room_id else "cancel", "allocation": str(allocation_id),
               "version": version, "reason": reason, "evidence": evidence,
               "exam_room_id": str(exam_room_id) if exam_room_id else None, "seat": seat}
    with transaction.atomic():
        member, old, room, prior, digest = _prepare(request, allocation_id, version, reason, evidence, key, details)
        # A free-text reference cannot establish evidence ownership or authenticity.
        # Keep all mutations disabled until an approved evidence service is implemented and verified.
        raise HttpError(503, "Allocation changes are unavailable pending the approved evidence workflow")
        if prior is not None:
            return prior
        before = {"allocation_id": str(old.id), "exam_room_id": str(old.exam_room_id), "seat": old.seat,
                  "registration_id": str(old.registration_id), "snapshot": old.snapshot, "active": True}
        replacement = None
        if exam_room_id:
            target, target_session = scope(member.tenant_id, exam_room_id)
            if target.exam_id != room.exam_id:
                raise HttpError(422, "Target room must belong to the same examination")
            if target_session and target_session.status == "open":
                raise HttpError(409, "Target room has an open session")
            if target_session:
                if target_session.status != "closed" or target_session.closure_snapshot is None:
                    raise HttpError(409, "Target session closure evidence is unavailable")
                authorize(request, "allocations.correct.closed", roles={Membership.Role.EXAM_SUPERVISOR, Membership.Role.CORRECTION_OFFICER}, write=True)
            if target.id != room.id and Allocation.objects.filter(tenant_id=member.tenant_id, exam_room=target, active=True).count() >= target.capacity:
                raise HttpError(409, "Target room capacity is full")
            if not isinstance(seat, int) or isinstance(seat, bool) or not 1 <= seat <= target.capacity or seat > target.room.capacity:
                raise HttpError(422, "Seat exceeds room capacity")
            if target.id == room.id and seat == old.seat:
                raise HttpError(409, "The selected seat is unchanged")
            if old.registration.status != "registered":
                raise HttpError(422, "Registration is not active")
            _, _, _, eligibility = validate_registration(member.tenant_id, old.registration.student_id,
                old.registration.exam_id, old.registration.subject_id, "registered")
            if eligibility.id != old.registration.eligibility_id:
                raise HttpError(409, "Registration eligibility changed")
            if not Assignment.objects.filter(tenant_id=member.tenant_id, exam_room=target, active=True,
                    invigilator__tenant_id=member.tenant_id, invigilator__active=True, invigilator__eligible=True,
                    invigilator__membership__tenant_id=member.tenant_id, invigilator__membership__is_active=True,
                    invigilator__membership__user__is_active=True,
                    invigilator__membership__role=Membership.Role.INVIGILATOR).exists():
                raise HttpError(409, "An active assigned invigilator is required")
            if Allocation.objects.filter(tenant_id=member.tenant_id, exam_room=target, seat=seat,
                                         active=True).exclude(id=old.id).exists():
                raise HttpError(409, "Seat already allocated")
        old.active = False
        old.version += 1
        old.save(update_fields=["active", "version", "updated_at"])
        if exam_room_id:
            replacement = Allocation.objects.create(tenant_id=member.tenant_id, registration=old.registration,
                exam_room=target, seat=seat, snapshot={**old.snapshot, "supersedes": str(old.id)})
        after = {"active": False, "replacement_id": str(replacement.id) if replacement else None,
                 "seat": seat if replacement else None, "exam_room_id": str(target.id) if replacement else None,
                 "evidence": evidence.strip()}
        for obj in ([old, replacement] if replacement else [old]):
            Change.objects.create(tenant_id=member.tenant_id, actor=request.user,
                kind="allocation.corrected" if replacement else "allocation.cancelled",
                object_id=obj.id, reason=reason.strip(), before=before, after=after)
        result = {"allocation_id": str(old.id), "replacement_id": str(replacement.id) if replacement else None}
        Confirmation.objects.create(tenant_id=member.tenant_id, actor=request.user, key=key, digest=digest, result=result)
        record_event(action="allocation.corrected" if replacement else "allocation.cancelled",
            outcome="success", actor=request.user, tenant=member.tenant, target_type="Allocation", target_id=old.id,
            reason=reason.strip(), context={"before": {"allocation_id": str(old.id), "exam_room_id": str(room.id),
                     "seat": before["seat"], "active": True}, "after": {k: v for k, v in after.items() if k != "evidence"}})
        return result