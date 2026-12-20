import re
import unicodedata
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from ninja.errors import HttpError

from apps.academic import models as academic, services as catalog
from apps.identity.audit import record_event
from apps.identity.step_up import require_recent_step_up
from apps.tenancy.models import Membership
from apps.tenancy.services import require_permission
from . import models as m

READ_ROLES = frozenset(Membership.Role.values)
ADMIN = {Membership.Role.EXAM_ADMIN}
REVIEWERS = {Membership.Role.EXAM_ADMIN, Membership.Role.EXAM_SUPERVISOR}


def authorize(request, permission, *, roles=READ_ROLES, write=False):
    membership = require_permission(request, permission, eligible_roles=roles, lock=write)
    if write:
        require_recent_step_up(request, membership, lock=True)
    return membership


def parse_id(value, label):
    try:
        return UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        raise HttpError(422, f"Invalid {label}") from None


def owned(model, tenant_id, value, label, *, active=False):
    query = model.objects.filter(tenant_id=tenant_id, pk=parse_id(value, label))
    if active:
        fields = {field.name for field in model._meta.concrete_fields}
        active_fields = fields.intersection({"active", "is_active"})
        if len(active_fields) != 1:
            raise ValueError(f"{model.__name__} must declare exactly one active-state field")
        query = query.filter(**{active_fields.pop(): True})
    record = query.first()
    if not record:
        raise HttpError(422, f"Invalid or unavailable {label}")
    return record


def reason_text(value):
    if not isinstance(value, str) or not 8 <= len(value.strip()) <= 500:
        raise HttpError(422, "A reason of 8–500 characters is required")
    return value.strip()


def normalize_usn(value):
    if not isinstance(value, str):
        raise HttpError(422, "USN must be text")
    value = unicodedata.normalize("NFKC", value).strip().upper()
    if len(value) > 40 or not re.fullmatch(r"[A-Z0-9][A-Z0-9._/-]*", value):
        raise HttpError(422, "Invalid USN")
    return value


def clean(record):
    try:
        record.full_clean()
    except ValidationError as exc:
        raise HttpError(422, str(exc)) from None


def student_data(student):
    return {
        "id": str(student.id), "usn": student.usn, "student_name": student.student_name,
        "student_email": student.student_email, "department": student.department, "branch": student.branch,
        "semester": student.semester, "academic_year_id": str(student.academic_year_id),
        "programme_id": str(student.programme_id), "course_id": str(student.course_id) if student.course_id else None,
        "is_active": student.is_active, "version": student.version,
    }


def validate_student(student, tenant_id, *, active=True):
    if student.tenant_id != tenant_id or (active and not student.is_active):
        raise HttpError(422, "Student is unavailable")
    for parent in (student.academic_year, student.programme, student.course):
        if parent:
            catalog.validate_relationships(parent, tenant_id, require_active=active)
    if student.course_id and student.course.programme_id != student.programme_id:
        raise HttpError(422, "Student course does not belong to programme")
    catalog._require_year_regulation(tenant_id, student.academic_year_id, student.programme.regulation_id, active)


STUDENT_FIELDS = {"usn", "student_name", "student_email", "department", "branch", "semester",
                  "academic_year", "programme", "course", "is_active"}


def apply_student(student, values, tenant_id):
    if not isinstance(values, dict) or set(values) - STUDENT_FIELDS:
        raise HttpError(422, "Unknown student fields")
    for key, value in values.items():
        if key in {"academic_year", "programme", "course"}:
            if key == "course" and value is None:
                student.course = None
            else:
                model = {"academic_year": academic.AcademicYear, "programme": academic.Programme,
                         "course": academic.Course}[key]
                setattr(student, key, owned(model, tenant_id, value, key, active=True))
        elif key == "usn":
            student.usn = normalize_usn(value)
        elif key == "is_active":
            if not isinstance(value, bool):
                raise HttpError(422, "Invalid active status")
            student.is_active = value
        else:
            field = m.Student._meta.get_field(key)
            try:
                setattr(student, key, field.to_python(value))
            except (ValidationError, TypeError, ValueError):
                raise HttpError(422, f"Invalid {key}") from None
    clean(student)
    validate_student(student, tenant_id, active=student.is_active)


def create_student(request, values):
    try:
        with transaction.atomic():
            member = authorize(request, "students.write", roles=ADMIN, write=True)
            student = m.Student(tenant_id=member.tenant_id)
            apply_student(student, values, member.tenant_id)
            student.save()
            record_event(action="student.created", outcome="success", actor=request.user, tenant=member.tenant,
                         target_type="Student", target_id=student.id, context={"version": student.version})
            return student
    except IntegrityError:
        raise HttpError(409, "Student identifier already exists") from None


def correct_student(request, student_id, values, version, reason):
    reason = reason_text(reason)
    try:
        with transaction.atomic():
            member = authorize(request, "students.correct", roles=ADMIN, write=True)
            student = owned(m.Student, member.tenant_id, student_id, "student")
            if student.version != version:
                raise HttpError(409, "Student changed; reload before correcting")
            before = student_data(student)
            apply_student(student, values, member.tenant_id)
            student.version += 1
            student.save()
            after = student_data(student)
            m.StudentChange.objects.create(tenant_id=member.tenant_id, student=student, actor=request.user,
                                           reason=reason, before=before, after=after)
            record_event(action="student.corrected", outcome="success", actor=request.user, tenant=member.tenant,
                         target_type="Student", target_id=student.id, reason=reason,
                         context={"version": student.version})
            return student
    except IntegrityError:
        raise HttpError(409, "Student identifier conflicts with an existing record") from None