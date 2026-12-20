from uuid import UUID
from django.db import transaction
from django.views.decorators.csrf import csrf_protect
from ninja import Router, Schema
from ninja.errors import HttpError

from apps.identity.audit import audit_denials
from apps.tenancy.models import Membership
from apps.tenancy.services import require_permission
from . import services
from .models import PhysicalQR, QRHistory

router = Router()


class ScanIn(Schema):
    session_id: UUID
    payload: str


class VerifyIn(Schema):
    usn: str


class CorrectionIn(Schema):
    allocation_id: UUID
    usn: str
    version: int
    reason: str


@router.post("/scan")
@csrf_protect
@audit_denials("qr.scan")
def scan(request, payload: ScanIn):
    qr = services.scan(request, payload.session_id, payload.payload)
    return {"id": str(qr.id), "physical_id": qr.physical_id, "raw_payload": qr.raw_payload,
            "pending": qr.allocation_id is None, "version": qr.version}


@router.post("/{scan_id}/verify-usn")
@csrf_protect
@audit_denials("qr.verify_usn")
def verify_usn(request, scan_id: UUID, payload: VerifyIn):
    return services.associate(request, scan_id, payload.usn)


@router.post("/{scan_id}/correct")
@csrf_protect
@audit_denials("qr.correct")
def correct(request, scan_id: UUID, payload: CorrectionIn):
    qr = services.correct(request, scan_id, payload.allocation_id, payload.usn, payload.version, payload.reason)
    return {"id": str(qr.id), "physical_id": qr.physical_id, "version": qr.version}


@router.get("/pending/{session_id}")
@audit_denials("qr.pending")
def pending(request, session_id: UUID):
    with transaction.atomic():
        member, session, _ = services.invigilator_scope(request, session_id, "attendance.qr.scan")
        rows = PhysicalQR.objects.filter(tenant_id=member.tenant_id, session=session,
                                         allocation__isnull=True).order_by("scanned_at", "id")
        return [{"id": str(q.id), "physical_id": q.physical_id, "raw_payload": q.raw_payload,
                 "scanned_at": q.scanned_at, "version": q.version} for q in rows]


@router.get("/review/{session_id}")
@audit_denials("qr.review")
def review(request, session_id: UUID):
    member = require_permission(request, "attendance.qr.review",
        eligible_roles={Membership.Role.EXAM_ADMIN, Membership.Role.EXAM_SUPERVISOR, Membership.Role.CORRECTION_OFFICER})
    rows = PhysicalQR.objects.filter(tenant_id=member.tenant_id, session_id=session_id,
        session__tenant_id=member.tenant_id, session__exam_room__tenant_id=member.tenant_id).order_by("scanned_at", "id")
    return [{"id": str(q.id), "physical_id": q.physical_id, "pending": q.allocation_id is None,
             "allocation_id": str(q.allocation_id) if q.allocation_id else None,
             "scanned_at": q.scanned_at, "version": q.version} for q in rows]


@router.get("/{scan_id}/history")
@audit_denials("qr.history")
def history(request, scan_id: UUID):
    member = require_permission(request, "attendance.qr.review",
        eligible_roles={Membership.Role.EXAM_ADMIN, Membership.Role.EXAM_SUPERVISOR, Membership.Role.CORRECTION_OFFICER})
    if not PhysicalQR.objects.filter(id=scan_id, tenant_id=member.tenant_id).exists():
        raise HttpError(404, "QR not found")
    return [{"action": h.action, "actor_id": str(h.actor_id), "reason": h.reason, "created_at": h.created_at,
             "before": h.before, "after": h.after}
            for h in QRHistory.objects.filter(qr_id=scan_id, tenant_id=member.tenant_id).order_by("created_at", "id")]