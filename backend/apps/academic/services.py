"""Tenant-scoped academic operations. All writes use the identity permission boundary."""
import re
import unicodedata
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import IntegrityError, models, transaction
from django.utils import timezone
from ninja.errors import HttpError

from apps.identity.audit import record_event
from apps.identity.step_up import require_recent_step_up
from apps.tenancy.models import Membership
from apps.tenancy.services import require_permission
from . import models as m

READ_ROLES = frozenset(Membership.Role.values)
WRITE_ROLES = {Membership.Role.EXAM_ADMIN}
READ_PERMISSION = "academic.catalog.read"
WRITE_PERMISSION = "academic.catalog.write"
KINDS = {
    "years": (m.AcademicYear, {"label", "starts_on", "ends_on"}),
    "regulations": (m.Regulation, {"code", "name", "effective_from", "effective_to"}),
    "year-regulations": (m.AcademicYearRegulation, {"academic_year", "regulation"}),
    "terms": (m.Term, {"academic_year", "name", "sequence", "starts_on", "ends_on"}),
    "programmes": (m.Programme, {"code", "name", "regulation"}),
    "courses": (m.Course, {"programme", "regulation", "code", "name", "duration_terms"}),
    "subjects": (m.Subject, {"programme", "course", "source_academic_year", "source_term",
                              "code", "name", "semester", "availability_type"}),
    "exam-sessions": (m.ExamSession, {"academic_year", "programme", "term", "name", "starts_at", "ends_at"}),
}


def normalize_code(value):
    if not isinstance(value, str):
        raise HttpError(422, "Code must be text")
    code = unicodedata.normalize("NFKC", value).strip().upper()
    if len(code) > 32 or not re.fullmatch(r"[A-Z0-9][A-Z0-9._/-]*", code):
        raise HttpError(422, "Code must contain only letters A–Z, digits, dots, underscores, slashes or hyphens")
    return code


def model_for(kind):
    if kind not in KINDS:
        raise HttpError(404, "Unknown academic catalog")
    return KINDS[kind]


def read_membership(request):
    return require_permission(request, READ_PERMISSION, eligible_roles=READ_ROLES)


def write_membership(request):
    membership = require_permission(request, WRITE_PERMISSION, eligible_roles=WRITE_ROLES, lock=True)
    require_recent_step_up(request, membership, lock=True)
    return membership


def _parents(record):
    for field in record._meta.fields:
        if field.is_relation and field.name != "tenant":
            parent_id = getattr(record, field.attname)
            if parent_id is not None:
                yield field.name, getattr(record, field.name)


def validate_relationships(record, tenant_id, *, require_active=True, seen=None):
    seen = set() if seen is None else seen
    key = (type(record), record.pk)
    if key in seen:
        return
    seen.add(key)
    if record.tenant_id != tenant_id:
        raise HttpError(403, "Academic relationship belongs to another tenant")
    if require_active and not record.is_active:
        raise HttpError(422, "Academic record is inactive")
    for _, parent in _parents(record):
        validate_relationships(parent, tenant_id, require_active=require_active, seen=seen)
    if isinstance(record, (m.AcademicYear, m.Term)) and record.starts_on > record.ends_on:
        raise HttpError(422, "Invalid academic date range")
    if isinstance(record, m.ExamSession) and record.starts_at >= record.ends_at:
        raise HttpError(422, "Invalid examination date range")
    if isinstance(record, m.Term) and (record.starts_on < record.academic_year.starts_on
                                       or record.ends_on > record.academic_year.ends_on):
        raise HttpError(422, "Term must be within its academic year")
    if isinstance(record, m.Regulation) and record.effective_to and record.effective_to < record.effective_from:
        raise HttpError(422, "Invalid regulation date range")
    if isinstance(record, m.Course) and record.programme.regulation_id != record.regulation_id:
        raise HttpError(422, "Course regulation does not match programme")
    if isinstance(record, m.Subject):
        if record.course_id and record.course.programme_id != record.programme_id:
            raise HttpError(422, "Course does not belong to programme")
        if record.source_term_id and record.source_academic_year_id and record.source_term.academic_year_id != record.source_academic_year_id:
            raise HttpError(422, "Source term does not belong to academic year")
        year_id = record.source_academic_year_id or (record.source_term.academic_year_id if record.source_term_id else None)
        if year_id:
            _require_year_regulation(tenant_id, year_id, record.programme.regulation_id, require_active)
    if isinstance(record, m.ExamSession):
        if record.term.academic_year_id != record.academic_year_id:
            raise HttpError(422, "Term does not belong to academic year")
        _require_year_regulation(tenant_id, record.academic_year_id, record.programme.regulation_id, require_active)


def _require_year_regulation(tenant_id, year_id, regulation_id, active):
    query = m.AcademicYearRegulation.objects.filter(tenant_id=tenant_id, academic_year_id=year_id,
                                                     regulation_id=regulation_id)
    if active:
        query = query.filter(is_active=True)
    if not query.exists():
        raise HttpError(422, "Academic year is not mapped to the programme regulation")


def _convert_values(model, allowed, values, tenant_id):
    if not isinstance(values, dict) or set(values) - allowed:
        raise HttpError(422, "Unknown academic fields")
    result = {}
    for name, value in values.items():
        field = model._meta.get_field(name)
        if field.is_relation:
            if value is None and field.null:
                result[name] = None
                continue
            try:
                pk = UUID(str(value))
            except (ValueError, TypeError, AttributeError):
                raise HttpError(422, f"Invalid {name}") from None
            parent = field.remote_field.model.objects.filter(pk=pk, tenant_id=tenant_id, is_active=True).first()
            if parent is None:
                raise HttpError(422, f"Invalid or inactive {name}")
            result[name] = parent
        else:
            try:
                result[name] = field.to_python(value)
                if isinstance(field, models.DateTimeField) and result[name] and timezone.is_naive(result[name]):
                    raise ValueError("Timezone offset required")
            except (ValidationError, ValueError, TypeError):
                raise HttpError(422, f"Invalid {name}") from None
    if "code" in result:
        result["code"] = normalize_code(result["code"])
    return result


def _clean(record):
    try:
        record.full_clean()
    except ValidationError as exc:
        raise HttpError(422, str(exc)) from None


def create_record(request, kind, values):
    model, allowed = model_for(kind)
    try:
        with transaction.atomic():
            membership = write_membership(request)
            record = model(tenant_id=membership.tenant_id, **_convert_values(model, allowed, values, membership.tenant_id))
            _clean(record)
            validate_relationships(record, membership.tenant_id)
            record.save()
            record_event(action="academic.created", outcome="success", actor=request.user,
                         tenant=membership.tenant, target_type=model.__name__, target_id=record.pk,
                         context={"version": record.version})
            return record
    except IntegrityError:
        raise HttpError(409, "Academic record conflicts with an existing record") from None


def set_active(request, kind, pk, *, active, version, reason):
    model, _ = model_for(kind)
    reason = reason.strip()
    if not 8 <= len(reason) <= 500:
        raise HttpError(422, "A reason of 8–500 characters is required")
    with transaction.atomic():
        membership = write_membership(request)
        record = model.objects.select_for_update().filter(pk=pk, tenant_id=membership.tenant_id).first()
        if record is None:
            raise HttpError(404, "Academic record not found")
        if record.version != version:
            raise HttpError(409, "Academic record changed; reload before updating")
        before = record.is_active
        if active:
            record.is_active = True
            validate_relationships(record, membership.tenant_id)
        record.is_active = active
        record.version += 1
        record.save(update_fields=["is_active", "version", "updated_at"])
        record_event(action="academic.availability_changed", outcome="success", actor=request.user,
                     tenant=membership.tenant, target_type=model.__name__, target_id=record.pk, reason=reason,
                     context={"before": before, "after": active, "version": record.version})
        return record


def serialize(record):
    result = {}
    for field in record._meta.fields:
        if field.name == "tenant":
            continue
        value = getattr(record, field.attname)
        key = field.attname if field.is_relation else field.name
        result[key] = str(value) if isinstance(value, UUID) else value
    return result


def list_records(request, kind):
    membership = read_membership(request)
    model, _ = model_for(kind)
    rows = model.objects.filter(tenant_id=membership.tenant_id).order_by("created_at", "id")
    result = []
    for row in rows:
        validate_relationships(row, membership.tenant_id, require_active=False)
        result.append(serialize(row))
    return result


def resolve_subject(tenant_id, subject_id, *, programme_id, course_id, academic_year_id=None, term_id=None):
    """Explicit selection only. A null course means course-less, never a fallback."""
    subject = m.Subject.objects.filter(tenant_id=tenant_id, pk=subject_id, programme_id=programme_id,
                                        course_id=course_id).first()
    if subject is None:
        raise HttpError(422, "Subject does not match the selected academic scope")
    validate_relationships(subject, tenant_id)
    if academic_year_id:
        year = m.AcademicYear.objects.filter(tenant_id=tenant_id, pk=academic_year_id, is_active=True).first()
        if not year:
            raise HttpError(422, "Invalid academic year")
        validate_relationships(year, tenant_id)
        _require_year_regulation(tenant_id, academic_year_id, subject.programme.regulation_id, True)
        if ((subject.source_academic_year_id and subject.source_academic_year_id != academic_year_id)
                or (subject.source_term_id and subject.source_term.academic_year_id != academic_year_id)):
            raise HttpError(422, "Subject is unavailable for this academic year")
    if term_id:
        term = m.Term.objects.filter(tenant_id=tenant_id, pk=term_id, is_active=True).first()
        if not term or (academic_year_id and term.academic_year_id != academic_year_id):
            raise HttpError(422, "Invalid academic term")
        validate_relationships(term, tenant_id)
        _require_year_regulation(tenant_id, term.academic_year_id, subject.programme.regulation_id, True)
        if subject.source_academic_year_id and subject.source_academic_year_id != term.academic_year_id:
            raise HttpError(422, "Subject is unavailable for this academic year")
        if subject.source_term_id and subject.source_term_id != term_id:
            raise HttpError(422, "Subject is unavailable for this term")
    return subject


def available_subjects(request, *, programme_id=None, course_id=None, academic_year_id=None, term_id=None):
    membership = read_membership(request)
    query = m.Subject.objects.filter(tenant_id=membership.tenant_id, is_active=True)
    if programme_id:
        query = query.filter(programme_id=programme_id)
    if course_id:
        query = query.filter(course_id=course_id)
    result = []
    for row in query.order_by("code", "id"):
        try:
            resolve_subject(membership.tenant_id, row.id, programme_id=row.programme_id,
                            course_id=row.course_id, academic_year_id=academic_year_id, term_id=term_id)
        except HttpError:
            continue
        result.append(serialize(row))
    return result