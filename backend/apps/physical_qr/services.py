import json
import unicodedata
from urllib.parse import urlsplit, parse_qsl, unquote

from django.db import IntegrityError, transaction
from django.utils import timezone
from ninja.errors import HttpError

from apps.exam_allocation.models import Allocation, RoomSession
from apps.exam_allocation.session_lifecycle import _scope
from apps.identity.audit import record_event
from apps.student_registry.registrations import validate_registration
from apps.student_registry.students import normalize_usn, owned, reason_text
from apps.tenancy.models import Membership
from apps.tenancy.services import require_permission
from apps.identity.step_up import require_recent_step_up
from .models import PhysicalQR, QRHistory

KEYS = {"booklet_qr", "booklet_code", "booklet_id", "qr", "qr_code", "token", "code", "id"}


def canonical(value):
    if not isinstance(value, str) or not value or len(value) > 240:
        raise HttpError(422, "Invalid QR identifier")
    result = unicodedata.normalize("NFKC", value).strip().upper()
    if not result or len(result) > 240 or any(ord(c) < 32 or 127 <= ord(c) <= 159 for c in result):
        raise HttpError(422, "Invalid QR identifier")
    return result


def extract_payload(raw):
    if not isinstance(raw, str) or not raw or len(raw) > 4096:
        raise HttpError(422, "Invalid QR payload")
    if any(ord(c) < 32 or 127 <= ord(c) <= 159 for c in raw):
        raise HttpError(422, "Control characters are not permitted")
    text = raw.strip()
    if not text:
        raise HttpError(422, "Invalid QR payload")
    values = []
    if text.startswith(("{", "[")):
        try:
            obj = json.loads(text, object_pairs_hook=lambda pairs: pairs)
        except (ValueError, TypeError):
            raise HttpError(422, "Invalid JSON QR payload") from None
        if not isinstance(obj, list) or any(not isinstance(pair, tuple) or len(pair) != 2 for pair in obj):
            raise HttpError(422, "QR payload must be an object")
        values = [value for key, value in obj if key in KEYS]
    elif text.lower().startswith(("http://", "https://")):
        try:
            url = urlsplit(text)
            if not url.hostname or url.username or url.password or url.fragment:
                raise ValueError()
            values = [value for key, value in parse_qsl(url.query, keep_blank_values=True) if key in KEYS]
            if not values:
                segment = url.path.rstrip("/").split("/")[-1]
                values = [unquote(segment)] if segment else []
        except ValueError:
            raise HttpError(422, "Invalid QR URL") from None
    else:
        values = [text]
    if not values or any(not isinstance(v, str) for v in values):
        raise HttpError(422, "QR identifier is missing or ambiguous")
    identities = {canonical(value) for value in values}
    if len(identities) != 1:
        raise HttpError(422, "QR payload contains conflicting identifiers")
    return values[0].strip(), next(iter(identities))


def invigilator_scope(request, session_id, permission):
    member = require_permission(request, permission, eligible_roles={Membership.Role.INVIGILATOR}, lock=True)
    session = RoomSession.objects.select_for_update().filter(tenant_id=member.tenant_id, id=session_id).first()
    if not session or session.status != "open":
        raise HttpError(409, "An open assigned room session is required")
    room, assignment = _scope(member.tenant_id, session.exam_room_id)
    if session.assignment_id != assignment.id or assignment.invigilator.membership_id != member.id:
        raise HttpError(403, "You are not the assigned invigilator")
    return member, session, room


def _history(member, user, qr, action, before, after, reason=""):
    QRHistory.objects.create(tenant_id=member.tenant_id, qr=qr, actor=user, action=action,
                             before=before, after=after, reason=reason)
    record_event(action="qr." + action, outcome="success", actor=user, tenant=member.tenant,
                 target_type="PhysicalQR", target_id=qr.id, reason=reason, context=after)


def scan(request, session_id, raw):
    physical, identity = extract_payload(raw)
    try:
        with transaction.atomic():
            member, session, _ = invigilator_scope(request, session_id, "attendance.qr.scan")
            qr = PhysicalQR.objects.select_for_update().filter(tenant_id=member.tenant_id, canonical_id=identity).first()
            if qr:
                if qr.session_id != session.id:
                    raise HttpError(409, "QR already exists in another examination or room")
                if qr.raw_payload != raw:
                    raise HttpError(409, "QR identifier conflicts with a different physical payload")
                _history(member, request.user, qr, "rescanned", {}, {"pending": qr.allocation_id is None})
                return qr
            qr = PhysicalQR.objects.create(tenant_id=member.tenant_id, raw_payload=raw,
                physical_id=physical, canonical_id=identity, session=session, scanned_by=request.user)
            _history(member, request.user, qr, "scanned", {}, {"session_id": str(session.id)})
            return qr
    except IntegrityError:
        raise HttpError(409, "QR scan conflicts with an existing identifier") from None


def _allocation(tenant_id, room, usn):
    usn = normalize_usn(usn)
    results = list(Allocation.objects.filter(tenant_id=tenant_id, active=True, exam_room=room,
        registration__tenant_id=tenant_id, registration__student__tenant_id=tenant_id,
        registration__student__usn=usn, registration__status="registered")[:2])
    if len(results) != 1:
        raise HttpError(422, "Student not found uniquely in this room; check the USN")
    allocation = results[0]
    reg = allocation.registration
    if reg.exam_id != room.exam_id:
        raise HttpError(422, "Registration does not match the examination")
    _, _, _, eligibility = validate_registration(tenant_id, reg.student_id, reg.exam_id, reg.subject_id, "registered")
    if reg.eligibility_id != eligibility.id:
        raise HttpError(422, "Eligibility does not match the registration")
    return allocation


def associate(request, scan_id, usn):
    failure = None
    result = None
    try:
        with transaction.atomic():
            member = require_permission(request, "attendance.qr.associate",
                eligible_roles={Membership.Role.INVIGILATOR}, lock=True)
            qr = PhysicalQR.objects.select_for_update().filter(tenant_id=member.tenant_id, id=scan_id).first()
            if not qr:
                raise HttpError(404, "Pending QR scan not found")
            member, session, room = invigilator_scope(request, qr.session_id, "attendance.qr.associate")
            try:
                allocation = _allocation(member.tenant_id, room, usn)
                if qr.allocation_id and qr.allocation_id != allocation.id:
                    raise HttpError(409, "QR is associated with another student; correction is required")
                if PhysicalQR.objects.filter(tenant_id=member.tenant_id, allocation=allocation).exclude(id=qr.id).exists():
                    raise HttpError(409, "Student allocation already has a different QR")
                if not qr.allocation_id:
                    qr.allocation = allocation
                    qr.associated_at = timezone.now()
                    qr.version += 1
                    qr.save(update_fields=["allocation", "associated_at", "version"])
                    _history(member, request.user, qr, "associated", {}, {"allocation_id": str(allocation.id)})
                result = {"id": str(qr.id), "physical_id": qr.physical_id, "usn": allocation.registration.student.usn,
                          "student_name": allocation.registration.student.student_name}
            except HttpError as exc:
                failure = exc
                record_event(action="qr.verification_failed", outcome="denied", actor=request.user,
                    tenant=member.tenant, target_type="PhysicalQR", target_id=qr.id,
                    context={"status": exc.status_code})
        if failure:
            raise failure
        return result
    except IntegrityError:
        raise HttpError(409, "QR association conflicts with an existing mapping") from None


def correct(request, scan_id, allocation_id, usn, version, reason):
    reason = reason_text(reason)
    try:
        with transaction.atomic():
            member = require_permission(request, "attendance.qr.correct",
                eligible_roles={Membership.Role.CORRECTION_OFFICER, Membership.Role.EXAM_SUPERVISOR}, lock=True)
            require_recent_step_up(request, member, lock=True)
            qr = PhysicalQR.objects.select_for_update().filter(tenant_id=member.tenant_id, id=scan_id).first()
            if not qr or not qr.allocation_id or qr.version != version:
                raise HttpError(409, "Mapping is unavailable or has changed")
            session = qr.session
            if session.tenant_id != member.tenant_id or session.exam_room.tenant_id != member.tenant_id:
                raise HttpError(409, "Mapping scope is inconsistent")
            room, _ = _scope(member.tenant_id, session.exam_room_id)
            target = owned(Allocation, member.tenant_id, allocation_id, "allocation", active=True)
            if target.exam_room_id != room.id or target.registration.tenant_id != member.tenant_id:
                raise HttpError(422, "Target student is not allocated to this examination room")
            verified = _allocation(member.tenant_id, room, usn)
            if verified.id != target.id:
                raise HttpError(422, "Student identity could not be verified")
            if PhysicalQR.objects.filter(tenant_id=member.tenant_id, allocation=target).exclude(id=qr.id).exists():
                raise HttpError(409, "Student allocation already has a different QR")
            previous = str(qr.allocation_id)
            qr.allocation = target
            qr.version += 1
            qr.save(update_fields=["allocation", "version"])
            _history(member, request.user, qr, "corrected", {"allocation_id": previous},
                     {"allocation_id": str(target.id)}, reason)
            return qr
    except IntegrityError:
        raise HttpError(409, "QR correction conflicts with another mapping") from None