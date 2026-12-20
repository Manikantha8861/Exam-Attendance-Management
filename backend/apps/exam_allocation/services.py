"""Stage 5 allocation services. All mutation paths require a transaction."""
import hashlib
import json
from datetime import timedelta
from django.utils import timezone

from django.db import transaction
from django.core import signing
from ninja.errors import HttpError

from apps.identity.audit import record_event
from apps.student_registry import models as registry
from apps.student_registry.registrations import validate_registration
from apps.student_registry.students import ADMIN, authorize, owned, reason_text
from .models import Allocation, AllocationPreview, Assignment, Change, Confirmation, ExamRoom


def validate_dataset(tenant_id, rows):
    if not isinstance(rows, list) or not 1 <= len(rows) <= 500:
        raise HttpError(422, "Provide 1–500 allocation rows")
    result, errors, registrations, seats, room_counts = [], [], set(), set(), {}
    for index, row in enumerate(rows, 1):
        try:
            if not isinstance(row, dict) or set(row) != {"registration_id", "exam_room_id", "seat"}:
                raise HttpError(422, "Each row requires registration_id, exam_room_id and seat")
            seat = row["seat"]
            if not isinstance(seat, int) or isinstance(seat, bool) or seat < 1:
                raise HttpError(422, "Seat must be a positive integer")
            reg = owned(registry.ExamRegistration, tenant_id, row["registration_id"], "registration")
            if reg.status != "registered":
                raise HttpError(422, "Registration is not active")
            student, exam, subject, eligibility = validate_registration(
                tenant_id, reg.student_id, reg.exam_id, reg.subject_id, "registered")
            if reg.eligibility_id != eligibility.id:
                raise HttpError(422, "Registration eligibility does not match")
            room = owned(ExamRoom, tenant_id, row["exam_room_id"], "examination room", active=True)
            from .session_lifecycle import require_pre_session
            require_pre_session(tenant_id, room)
            if room.exam_id != exam.id or room.exam.tenant_id != tenant_id or room.room.tenant_id != tenant_id:
                raise HttpError(422, "Room does not belong to the examination")
            if not room.room.active or room.capacity > room.room.capacity or seat > room.capacity:
                raise HttpError(422, "Room is inactive or seat exceeds capacity")
            assignment = Assignment.objects.filter(tenant_id=tenant_id, exam_room=room, active=True,
                invigilator__tenant_id=tenant_id, invigilator__active=True, invigilator__eligible=True,
                invigilator__membership__tenant_id=tenant_id, invigilator__membership__is_active=True,
                invigilator__membership__user__is_active=True,
                invigilator__membership__role="invigilator").first()
            if not assignment:
                raise HttpError(422, "An active assigned invigilator is required")
            key = (str(room.id), seat)
            if str(reg.id) in registrations or key in seats:
                raise HttpError(409, "Duplicate registration or seat in dataset")
            if Allocation.objects.filter(tenant_id=tenant_id, registration=reg, active=True).exists():
                raise HttpError(409, "Registration is already allocated")
            if Allocation.objects.filter(tenant_id=tenant_id, exam_room=room, seat=seat, active=True).exists():
                raise HttpError(409, "Seat is already allocated")
            if Allocation.objects.filter(tenant_id=tenant_id, active=True, registration__student=student,
                exam_room__exam__starts_at__lt=exam.ends_at,
                exam_room__exam__ends_at__gt=exam.starts_at).exists():
                raise HttpError(409, "Student has an overlapping allocation")
            for prior in result:
                if prior["student_id"] == str(student.id) and prior["starts_at"] < exam.ends_at.isoformat() and prior["ends_at"] > exam.starts_at.isoformat():
                    raise HttpError(409, "Student has overlapping rows in this dataset")
            registrations.add(str(reg.id))
            seats.add(key)
            room_counts[str(room.id)] = room_counts.get(str(room.id), 0) + 1
            existing = Allocation.objects.filter(tenant_id=tenant_id, exam_room=room, active=True).count()
            if existing + room_counts[str(room.id)] > room.capacity:
                raise HttpError(409, "Room capacity exceeded")
            result.append({"registration_id": str(reg.id), "exam_room_id": str(room.id), "seat": seat,
                           "student_id": str(student.id), "starts_at": exam.starts_at.isoformat(),
                           "ends_at": exam.ends_at.isoformat(), "registration_version": reg.version,
                           "eligibility_version": eligibility.version, "assignment_id": str(assignment.id),
                           "room_version": room.version, "subject_id": str(subject.id)})
        except HttpError as exc:
            errors.append({"row": index, "message": str(exc)})
    return result, errors


def preview(request, rows):
    with transaction.atomic():
        membership = authorize(request, "allocations.read")
        result, errors = validate_dataset(membership.tenant_id, rows)
        token = None
        if not errors:
            digest = hashlib.sha256(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            state = AllocationPreview.objects.create(tenant_id=membership.tenant_id, actor=request.user,
                dataset_digest=digest, expires_at=timezone.now() + timedelta(minutes=15))
            token = signing.dumps({"tenant": str(membership.tenant_id), "actor": str(request.user.pk),
                "input": rows, "resolved": result, "preview_id": str(state.id)},
                salt="allocation.preview", compress=True)
            record_event(action="allocation.preview_issued", outcome="success", actor=request.user,
                tenant=membership.tenant, target_type="AllocationPreview", target_id=state.id,
                context={"row_count": len(rows)})
        return {"rows": result, "errors": errors, "valid": not errors, "token": token}


def commit(request, rows, key, token):
    # Tenant-level lock shared with Stage 2 and registry mutations serializes authorized writers.
    with transaction.atomic():
        membership = authorize(request, "allocations.write", roles=ADMIN, write=True)
        encoded = json.dumps(rows, sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(encoded.encode()).hexdigest()
        prior = Confirmation.objects.filter(tenant_id=membership.tenant_id, key=key).first()
        if prior:
            if prior.actor_id != request.user.pk or prior.digest != digest:
                raise HttpError(409, "Confirmation key already used")
            return prior.result
        try:
            signed = signing.loads(token, salt="allocation.preview", max_age=900)
        except signing.BadSignature:
            raise HttpError(409, "Preview is invalid or expired") from None
        if signed.get("tenant") != str(membership.tenant_id) or signed.get("actor") != str(request.user.pk) or signed.get("input") != rows:
            raise HttpError(409, "Preview does not match this request")
        state = AllocationPreview.objects.select_for_update().filter(
            id=signed.get("preview_id"), tenant_id=membership.tenant_id, actor=request.user).first()
        if not state or state.revoked_at or state.consumed_key or state.expires_at <= timezone.now() or state.dataset_digest != digest:
            raise HttpError(409, "Preview is expired, revoked, consumed or invalid")
        result, errors = validate_dataset(membership.tenant_id, rows)
        if not errors and signed.get("resolved") != result:
            raise HttpError(409, "Allocation context changed; preview again")
        if errors or len(result) != len(rows):
            raise HttpError(422, json.dumps(errors))
        ids = []
        for item in result:
            reg = registry.ExamRegistration.objects.get(id=item["registration_id"], tenant_id=membership.tenant_id)
            allocation = Allocation.objects.create(
                tenant_id=membership.tenant_id, registration=reg, exam_room_id=item["exam_room_id"],
                seat=item["seat"], snapshot={"registration": reg.snapshot, "assignment_id": item["assignment_id"]})
            ids.append(str(allocation.id))
            Change.objects.create(tenant_id=membership.tenant_id, actor=request.user, kind="allocation.created",
                object_id=allocation.id, reason="Initial allocation", after={"seat": allocation.seat,
                "exam_room_id": str(allocation.exam_room_id), "registration_id": str(reg.id)})
        response = {"created": len(ids), "allocation_ids": ids}
        Confirmation.objects.create(tenant_id=membership.tenant_id, actor=request.user, key=key,
                                    digest=digest, result=response)
        state.consumed_key = key
        state.save(update_fields=["consumed_key", "updated_at"])
        record_event(action="allocation.preview_confirmed", outcome="success", actor=request.user,
                     tenant=membership.tenant, target_type="AllocationPreview", target_id=state.id,
                     context={"confirmation_key": str(key)})
        record_event(action="allocations.confirmed", outcome="success", actor=request.user,
                     tenant=membership.tenant, target_type="Confirmation", target_id=key,
                     context={"count": len(ids)})
        return response


def cancel_allocation(request, allocation_id, version, reason):
    reason = reason_text(reason)
    with transaction.atomic():
        membership = authorize(request, "allocations.correct", roles=ADMIN, write=True)
        allocation = owned(Allocation, membership.tenant_id, allocation_id, "allocation")
        if allocation.version != version or not allocation.active:
            raise HttpError(409, "Allocation changed or is already inactive")
        raise HttpError(409, "Cancellation disabled pending approved circumstances and session safeguards")
        allocation.active = False
        allocation.version += 1
        allocation.save(update_fields=["active", "version", "updated_at"])
        Change.objects.create(tenant_id=membership.tenant_id, actor=request.user, kind="allocation.cancelled",
            object_id=allocation.id, reason=reason, before={"active": True}, after={"active": False})
        record_event(action="allocation.cancelled", outcome="success", actor=request.user, tenant=membership.tenant,
                     target_type="Allocation", target_id=allocation.id, reason=reason)
        return allocation

def correct_allocation(request, allocation_id, *, exam_room_id, seat, version, reason):
    reason = reason_text(reason)
    with transaction.atomic():
        member = authorize(request, "allocations.correct", roles=ADMIN, write=True)
        old = owned(Allocation, member.tenant_id, allocation_id, "allocation")
        if not old.active or old.version != version:
            raise HttpError(409, "Allocation changed or is inactive")
        raise HttpError(409, "Correction disabled pending approved circumstances and session safeguards")
        before = {"exam_room_id": str(old.exam_room_id), "seat": old.seat, "active": True,
                  "registration_id": str(old.registration_id), "snapshot": old.snapshot}
        old.active = False
        old.version += 1
        old.save(update_fields=["active", "version", "updated_at"])
        rows = [{"registration_id": str(old.registration_id), "exam_room_id": str(exam_room_id), "seat": seat}]
        resolved, errors = validate_dataset(member.tenant_id, rows)
        if errors or len(resolved) != 1:
            raise HttpError(422, json.dumps(errors))
        item = resolved[0]
        replacement = Allocation.objects.create(tenant_id=member.tenant_id, registration=old.registration,
            exam_room_id=item["exam_room_id"], seat=item["seat"],
            snapshot={"registration": old.registration.snapshot, "assignment_id": item["assignment_id"],
                      "supersedes": str(old.id)})
        after = {"replacement_id": str(replacement.id), "exam_room_id": str(replacement.exam_room_id),
                 "seat": replacement.seat, "active": True}
        Change.objects.create(tenant_id=member.tenant_id, actor=request.user, kind="allocation.corrected",
                              object_id=old.id, reason=reason, before=before, after=after)
        Change.objects.create(tenant_id=member.tenant_id, actor=request.user, kind="allocation.replacement",
                              object_id=replacement.id, reason=reason, before=before, after=after)
        record_event(action="allocation.corrected", outcome="success", actor=request.user,
                     tenant=member.tenant, target_type="Allocation", target_id=old.id, reason=reason,
                     context={"replacement_id": str(replacement.id)})
        return replacement