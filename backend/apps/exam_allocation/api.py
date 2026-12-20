from uuid import UUID
from django.views.decorators.csrf import csrf_protect
from ninja import Router, Schema
from apps.identity.audit import audit_denials
from apps.student_registry.students import authorize
from . import management, services
from .audit import denied_change
from .models import Allocation, Assignment, ExamRoom, Invigilator, Room

router = Router()


class ProfileIn(Schema):
    membership_id: UUID
    eligible: bool = True


class RoomIn(Schema):
    code: str
    name: str
    capacity: int


class RoomConfigIn(Schema):
    exam_id: UUID
    room_id: UUID
    capacity: int


class AssignmentIn(Schema):
    exam_room_id: UUID
    invigilator_id: UUID
    reason: str
    force: bool = False
    grant_id: UUID | None = None


class RevokeIn(Schema):
    version: int
    reason: str
    force: bool = False
    grant_id: UUID | None = None
    evidence: str = ""
    key: UUID | None = None


class RowsIn(Schema):
    rows: list[dict]


class CommitIn(RowsIn):
    key: UUID
    token: str


@router.get("/catalog/{kind}")
@audit_denials("stage5.read")
def catalog(request, kind: str):
    from ninja.errors import HttpError
    member = authorize(request, "allocations.read")
    models = {"rooms": Room, "exam-rooms": ExamRoom, "invigilators": Invigilator,
              "assignments": Assignment, "allocations": Allocation}
    model = models.get(kind)
    if model is None:
        raise HttpError(404, "Unknown catalog")
    records = model.objects.filter(tenant_id=member.tenant_id).order_by("-created_at")[:200]
    return [{field.attname: str(getattr(obj, field.attname)) if field.is_relation or field.primary_key
             else getattr(obj, field.attname) for field in obj._meta.fields if field.name != "tenant"}
            for obj in records]


@router.post("/invigilators")
@csrf_protect
@audit_denials("invigilators.create")
def create_profile(request, payload: ProfileIn):
    obj = management.profile(request, payload.membership_id, payload.eligible)
    return {"id": str(obj.id)}


@router.post("/rooms")
@csrf_protect
@audit_denials("rooms.create")
def create_room(request, payload: RoomIn):
    obj = management.room_create(request, payload.code, payload.name, payload.capacity)
    return {"id": str(obj.id)}


@router.post("/exam-rooms")
@csrf_protect
@audit_denials("rooms.configure")
def configure_room(request, payload: RoomConfigIn):
    obj = management.room_configure(request, payload.exam_id, payload.room_id, payload.capacity)
    return {"id": str(obj.id)}


@router.post("/assignments")
@csrf_protect
@audit_denials("invigilators.assign")
def assign(request, payload: AssignmentIn):
    obj = management.assign(request, payload.exam_room_id, payload.invigilator_id, payload.reason,
                            force=payload.force, grant_id=payload.grant_id)
    return {"id": str(obj.id)}


@router.post("/assignments/{assignment_id}/revoke")
@csrf_protect
@denied_change("invigilators.revoke", "Assignment")
def revoke(request, assignment_id: UUID, payload: RevokeIn):
    from .assignment_changes import revoke as revoke_assignment
    from ninja.errors import HttpError
    if payload.key is None:
        raise HttpError(422, "Idempotency key is required")
    obj = revoke_assignment(request, assignment_id, payload.version, payload.reason, payload.key, payload.grant_id)
    return {"id": str(obj.id), "active": obj.active}


@router.post("/allocations/preview")
@csrf_protect
@audit_denials("allocations.preview")
def preview(request, payload: RowsIn):
    return services.preview(request, payload.rows)


@router.post("/allocations/commit")
@csrf_protect
@audit_denials("allocations.commit")
def commit(request, payload: CommitIn):
    from django.core import signing
    from ninja.errors import HttpError
    try:
        data = signing.loads(payload.token, salt="allocation.preview")
    except signing.BadSignature:
        raise HttpError(409, "Invalid preview") from None
    if data.get("import_batch_id"):
        raise HttpError(409, "Use import confirmation for this preview")
    return services.commit(request, payload.rows, payload.key, payload.token)


@router.post("/allocations/{allocation_id}/cancel")
@csrf_protect
@denied_change("allocations.cancel", "Allocation")
def cancel(request, allocation_id: UUID, payload: RevokeIn):
    from ninja.errors import HttpError
    from .allocation_changes import change
    if payload.key is None:
        raise HttpError(422, "Idempotency key is required")
    return change(request, allocation_id, version=payload.version, reason=payload.reason,
                  evidence=payload.evidence, key=payload.key)

class RoomCorrection(Schema):
    name: str
    capacity: int
    active: bool
    version: int
    reason: str


class ExamRoomCorrection(Schema):
    capacity: int
    active: bool
    version: int
    reason: str


class ProfileCorrection(Schema):
    active: bool
    eligible: bool
    version: int
    reason: str


@router.post("/rooms/{room_id}/correct")
@csrf_protect
@audit_denials("rooms.correct")
def correct_room(request, room_id: UUID, payload: RoomCorrection):
    from .corrections import update_room
    obj = update_room(request, room_id, **payload.dict())
    return {"id": str(obj.id), "version": obj.version}


@router.post("/exam-rooms/{room_id}/correct")
@csrf_protect
@audit_denials("rooms.configure")
def correct_exam_room(request, room_id: UUID, payload: ExamRoomCorrection):
    from .corrections import update_exam_room
    obj = update_exam_room(request, room_id, **payload.dict())
    return {"id": str(obj.id), "version": obj.version}


@router.post("/invigilators/{profile_id}/correct")
@csrf_protect
@audit_denials("invigilators.correct")
def correct_invigilator(request, profile_id: UUID, payload: ProfileCorrection):
    from .corrections import update_profile
    obj = update_profile(request, profile_id, **payload.dict())
    return {"id": str(obj.id), "version": obj.version}


@router.get("/history/{object_id}")
@audit_denials("stage5.history")
def history(request, object_id: UUID, limit: int = 50, offset: int = 0):
    from ninja.errors import HttpError
    from .models import Change
    member = authorize(request, "allocations.history")
    if limit < 1 or limit > 100 or offset < 0:
        raise HttpError(422, "Invalid pagination")
    changes = Change.objects.filter(tenant_id=member.tenant_id, object_id=object_id).order_by("-created_at", "-id")
    return {"total": changes.count(), "items": [
        {"id": str(row.id), "actor_id": str(row.actor_id), "kind": row.kind,
         "reason": row.reason, "created_at": row.created_at, "before": row.before, "after": row.after}
        for row in changes[offset:offset + limit]]}


from ninja import UploadedFile
from ninja import File, Form

@router.post("/allocations/preview-file")
@csrf_protect
@audit_denials("allocations.preview")
def preview_file(request, file: File[UploadedFile]):
    return import_preview(request, file, "")

@router.get("/allocations/search")
@audit_denials("allocations.search")
def allocation_search(request, exam_id: UUID = None, exam_room_id: UUID = None,
                      registration_id: UUID = None, active: bool = None, limit: int = 50, offset: int = 0):
    from ninja.errors import HttpError
    member = authorize(request, "allocations.read")
    if not 1 <= limit <= 100 or offset < 0:
        raise HttpError(422, "Invalid pagination")
    query = Allocation.objects.filter(tenant_id=member.tenant_id,
        exam_room__tenant_id=member.tenant_id, exam_room__exam__tenant_id=member.tenant_id,
        exam_room__room__tenant_id=member.tenant_id, registration__tenant_id=member.tenant_id)
    if exam_id:
        query = query.filter(exam_room__exam_id=exam_id)
    if exam_room_id:
        query = query.filter(exam_room_id=exam_room_id)
    if registration_id:
        query = query.filter(registration_id=registration_id)
    if active is not None:
        query = query.filter(active=active)
    query = query.order_by("-created_at", "-id")
    return {"total": query.count(), "items": [
        {"id": str(row.id), "registration_id": str(row.registration_id),
         "exam_room_id": str(row.exam_room_id), "seat": row.seat, "active": row.active,
         "version": row.version, "snapshot": row.snapshot, "created_at": row.created_at}
        for row in query[offset:offset + limit]]}

class AllocationCorrection(Schema):
    exam_room_id: UUID
    seat: int
    version: int
    reason: str
    evidence: str
    key: UUID


@router.post("/allocations/{allocation_id}/correct")
@csrf_protect
@denied_change("allocations.correct", "Allocation")
def correct_allocation(request, allocation_id: UUID, payload: AllocationCorrection):
    from .allocation_changes import change
    return change(request, allocation_id, exam_room_id=payload.exam_room_id, seat=payload.seat,
                  version=payload.version, reason=payload.reason, evidence=payload.evidence, key=payload.key)

class SimulationIn(Schema):
    exam_id: UUID
    registration_ids: list[UUID]
    exam_room_ids: list[UUID]


@router.post("/allocations/simulate")
@csrf_protect
@audit_denials("allocations.simulate")
def simulate(request, payload: SimulationIn):
    from .simulation import simulate as simulate_rows
    return simulate_rows(request, payload.exam_id, payload.registration_ids, payload.exam_room_ids)


def import_event(request, member, action, outcome, batch_id, context=None):
    from django.db import transaction
    from apps.identity.audit import record_event
    with transaction.atomic():
        record_event(action=action, outcome=outcome, actor=request.user, tenant=member.tenant,
                     target_type="ImportBatch", target_id=batch_id, context=context or {})


@router.post("/imports/preview")
@csrf_protect
@audit_denials("allocation.import.preview")
def import_preview(request, file: File[UploadedFile], mappings: Form[str] = ""):
    import json
    import uuid
    from ninja.errors import HttpError
    from .workbook import legacy_rows, workbook_rows
    member = authorize(request, "allocations.read")
    batch_id = str(uuid.uuid4())
    try:
        content = file.read(5 * 1024 * 1024 + 1)
        if mappings:
            try:
                selection = json.loads(mappings)
            except (ValueError, TypeError):
                raise HttpError(422, "Invalid row mapping JSON") from None
            rows, errors = legacy_rows(content, member.tenant_id, selection)
        else:
            rows, errors = workbook_rows(content, member.tenant_id)
        if errors:
            import_event(request, member, "allocation.import.preview_invalid", "denied", batch_id,
                         {"error_count": len(errors), "legacy": bool(mappings)})
            return {"batch_id": batch_id, "input_rows": rows, "rows": [], "errors": errors,
                    "valid": False, "token": None}
        if mappings:
            import_event(request, member, "allocation.import.resolution", "success", batch_id,
                         {"resolved_count": len(rows)})
        result = services.preview(request, rows)
        if result["valid"]:
            from django.core import signing
            signed = signing.loads(result["token"], salt="allocation.preview")
            signed["import_batch_id"] = batch_id
            result["token"] = signing.dumps(signed, salt="allocation.preview", compress=True)
        import_event(request, member, "allocation.import.preview", "success" if result["valid"] else "denied",
                     batch_id, {"row_count": len(rows), "error_count": len(result["errors"]),
                                "legacy": bool(mappings)})
        return {**result, "input_rows": rows, "batch_id": batch_id}
    except HttpError as exc:
        import_event(request, member, "allocation.import.rejected", "denied", batch_id,
                     {"http_status": exc.status_code})
        raise


class ImportCommitIn(CommitIn):
    batch_id: UUID


@router.post("/imports/commit")
@csrf_protect
@audit_denials("allocation.import.commit")
def import_commit(request, payload: ImportCommitIn):
    from django.db import transaction
    from ninja.errors import HttpError
    from apps.identity.audit import record_event
    from apps.student_registry.students import ADMIN
    from .models import Confirmation
    member = authorize(request, "allocations.read")
    try:
        with transaction.atomic():
            member = authorize(request, "allocations.write", roles=ADMIN, write=True)
            from django.core import signing
            try:
                preview_data = signing.loads(payload.token, salt="allocation.preview")
            except signing.BadSignature:
                raise HttpError(409, "Invalid import preview") from None
            if preview_data.get("import_batch_id") != str(payload.batch_id):
                raise HttpError(409, "Import batch does not match preview")
            was_committed = Confirmation.objects.filter(tenant_id=member.tenant_id, key=payload.key).exists()
            result = services.commit(request, payload.rows, payload.key, payload.token)
            record_event(action="allocation.import.retry" if was_committed else "allocation.import.committed",
                outcome="success", actor=request.user, tenant=member.tenant, target_type="ImportBatch",
                target_id=payload.batch_id, context={"confirmation_id": str(payload.key), "count": result["created"]})
            return result
    except HttpError as exc:
        import_event(request, member, "allocation.import.commit_failed", "denied", payload.batch_id,
                     {"http_status": exc.status_code})
        raise

class AbandonImport(Schema):
    batch_id: UUID
    token: str


@router.post("/imports/abandon")
@csrf_protect
@audit_denials("allocation.import.abandon")
def abandon_import(request, payload: AbandonImport):
    from django.core import signing
    from ninja.errors import HttpError
    member = authorize(request, "allocations.read")
    try:
        data = signing.loads(payload.token, salt="allocation.preview", max_age=900)
    except signing.BadSignature:
        raise HttpError(409, "Preview is invalid or expired") from None
    if (data.get("import_batch_id") != str(payload.batch_id) or data.get("actor") != str(request.user.pk)
            or data.get("tenant") != str(member.tenant_id)):
        raise HttpError(403, "Preview does not belong to this user and tenant")
    revoke_preview(request, payload.token, batch_id=payload.batch_id)
    return {"revoked": True}

def revoke_preview(request, token, *, batch_id=None):
    from django.core import signing
    from django.db import transaction
    from django.utils import timezone
    from ninja.errors import HttpError
    from apps.identity.audit import record_event
    from .models import AllocationPreview
    with transaction.atomic():
        member = authorize(request, "allocations.read")
        try:
            data = signing.loads(token, salt="allocation.preview", max_age=900)
        except signing.BadSignature:
            raise HttpError(409, "Preview is invalid or expired") from None
        if (data.get("tenant") != str(member.tenant_id) or data.get("actor") != str(request.user.pk)
                or (batch_id is not None and data.get("import_batch_id") != str(batch_id))):
            raise HttpError(403, "Preview does not belong to this user and tenant")
        state = AllocationPreview.objects.select_for_update().filter(
            id=data.get("preview_id"), tenant_id=member.tenant_id, actor=request.user).first()
        if not state or state.expires_at <= timezone.now() or state.consumed_key:
            raise HttpError(409, "Preview is expired or already confirmed")
        if not state.revoked_at:
            state.revoked_at = timezone.now()
            state.save(update_fields=["revoked_at", "updated_at"])
            record_event(action="allocation.preview_revoked", outcome="success", actor=request.user,
                         tenant=member.tenant, target_type="AllocationPreview", target_id=state.id)
            if batch_id:
                record_event(action="allocation.import.abandoned", outcome="success", actor=request.user,
                             tenant=member.tenant, target_type="ImportBatch", target_id=batch_id)
        return state


class PreviewRevokeIn(Schema):
    token: str


@router.post("/allocations/preview/revoke")
@csrf_protect
@audit_denials("allocation.preview.revoke")
def revoke_allocation_preview(request, payload: PreviewRevokeIn):
    state = revoke_preview(request, payload.token)
    return {"revoked": bool(state.revoked_at)}


class SessionOpenIn(Schema):
    exam_room_id: UUID


class SessionCloseIn(Schema):
    version: int
    reason: str


@router.post("/sessions/open")
@csrf_protect
@audit_denials("session.open")
def open_room_session(request, payload: SessionOpenIn):
    from .session_lifecycle import open_session
    obj = open_session(request, payload.exam_room_id)
    return {"id": str(obj.id), "status": obj.status, "version": obj.version}


@router.post("/sessions/{session_id}/close")
@csrf_protect
@audit_denials("session.close")
def close_room_session(request, session_id: UUID, payload: SessionCloseIn):
    from .session_lifecycle import close_session
    obj = close_session(request, session_id, payload.version, payload.reason)
    return {"id": str(obj.id), "status": obj.status, "version": obj.version,
            "closure_snapshot": obj.closure_snapshot}

@router.post("/sessions/{session_id}/reopen")
@csrf_protect
@audit_denials("session.reopen")
def reopen_room_session(request, session_id: UUID, payload: SessionCloseIn):
    from .session_lifecycle import reopen_session
    obj = reopen_session(request, session_id, payload.version, payload.reason)
    return {"id": str(obj.id), "status": obj.status, "version": obj.version}

class ReplaceAssignmentIn(Schema):
    key: UUID
    exam_room_id: UUID
    invigilator_id: UUID
    version: int
    reason: str
    grant_id: UUID | None = None


@router.post("/assignments/replace")
@csrf_protect
@denied_change("invigilators.replace", "ExamRoom")
def replace_assignment(request, payload: ReplaceAssignmentIn):
    from .assignment_changes import replace
    obj = replace(request, payload.exam_room_id, payload.invigilator_id, payload.version,
                  payload.reason, payload.key, payload.grant_id)
    return {"id": str(obj.id), "version": obj.version}

@router.get("/capabilities")
@audit_denials("allocation.capabilities")
def capabilities(request, exam_room_id: UUID):
    from apps.tenancy.services import resolve_membership
    from apps.identity.step_up import require_recent_step_up
    from apps.tenancy.models import Membership
    from ninja.errors import HttpError
    from .assignment_changes import scope
    from django.db import transaction
    with transaction.atomic():
        member = resolve_membership(request, lock=True)
        room, session = scope(member.tenant_id, exam_room_id)
        try:
            require_recent_step_up(request, member, lock=True)
            fresh = True
        except HttpError:
            fresh = False
        permissions = member.permissions if isinstance(member.permissions, list) else []
        state = session.status if session else "not_started"
        assignment = (fresh and member.role == Membership.Role.EXAM_SUPERVISOR
            and "invigilators.assign" in permissions and "attendance.force_invigilator_assignment" in permissions
            and state == "not_started")
        # Correction and cancellation are fail-closed until approved evidence handling exists.
        allocation = False
        return {"session_state": state, "assignment_change": assignment,
                "allocation_change": allocation, "emergency_assignment": False}