"""Capacity-aware proposed seating. No allocation rows are written."""
from ninja.errors import HttpError

from apps.student_registry import models as registry
from apps.student_registry.students import authorize, owned
from .models import Allocation, ExamRoom
from .services import preview, validate_dataset


def simulate(request, exam_id, registration_ids, exam_room_ids):
    member = authorize(request, "allocations.read")
    if not 1 <= len(registration_ids) <= 500 or not 1 <= len(exam_room_ids) <= 100:
        raise HttpError(422, "Select 1–500 registrations and 1–100 rooms")
    if len({str(value) for value in registration_ids}) != len(registration_ids):
        raise HttpError(422, "Duplicate registration selection")
    if len({str(value) for value in exam_room_ids}) != len(exam_room_ids):
        raise HttpError(422, "Duplicate room selection")
    rooms = []
    for value in exam_room_ids:
        room = owned(ExamRoom, member.tenant_id, value, "exam room", active=True)
        if str(room.exam_id) != str(exam_id) or room.exam.tenant_id != member.tenant_id or room.room.tenant_id != member.tenant_id:
            raise HttpError(422, "A selected room does not belong to the examination")
        rooms.append(room)
    proposed, unallocated = [], []
    for value in registration_ids:
        try:
            registration = owned(registry.ExamRegistration, member.tenant_id, value, "registration")
            if str(registration.exam_id) != str(exam_id):
                raise HttpError(422, "Registration belongs to another examination")
            placed = False
            reasons = set()
            for room in rooms:
                occupied = set(Allocation.objects.filter(tenant_id=member.tenant_id, exam_room=room,
                    active=True).values_list("seat", flat=True))
                occupied.update(row["seat"] for row in proposed if row["exam_room_id"] == str(room.id))
                # Capacity bounds are guarded to avoid iterating an unbounded range.
                for seat in range(1, min(room.capacity, 100000) + 1):
                    if seat in occupied:
                        continue
                    candidate = {"registration_id": str(registration.id), "exam_room_id": str(room.id), "seat": seat}
                    _, errors = validate_dataset(member.tenant_id, proposed + [candidate])
                    if not errors:
                        proposed.append(candidate)
                        placed = True
                    else:
                        reasons.update(item["message"] for item in errors)
                    break
                if placed:
                    break
            if not placed:
                unallocated.append({"registration_id": str(registration.id),
                    "reasons": sorted(reasons) or ["No available seat in selected rooms"]})
        except HttpError as exc:
            unallocated.append({"registration_id": str(value), "reasons": [str(exc)]})
    if unallocated or not proposed:
        return {"input_rows": proposed, "rows": [], "unallocated": unallocated,
                "valid": False, "token": None}
    result = preview(request, proposed)
    return {**result, "input_rows": proposed, "unallocated": []}