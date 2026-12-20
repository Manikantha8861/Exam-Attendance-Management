from uuid import UUID

from ninja import UploadedFile
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_protect
from ninja import File, Form, Router, Schema
from pydantic import Field
from ninja.errors import HttpError
from django.db.models import Q

from apps.identity.audit import audit_denials
from . import models as m, students, registrations, imports

router = Router()


class ValuesIn(Schema):
    values: dict


class CorrectionIn(Schema):
    values: dict
    version: int = Field(ge=1)
    reason: str = Field(min_length=8, max_length=500)


class RegistrationIn(Schema):
    student_id: UUID
    exam_id: UUID
    subject_id: UUID
    status: str = "registered"


class StatusIn(Schema):
    status: str
    version: int = Field(ge=1)
    reason: str = Field(min_length=8, max_length=500)


class EligibilityIn(Schema):
    student_id: UUID
    exam_id: UUID
    subject_id: UUID
    status: str
    reason: str = Field(min_length=8, max_length=500)
    version: int | None = Field(default=None, ge=1)


class PreviewIn(Schema):
    exam_id: UUID
    rows: list[dict]


def page(query, limit, offset, serialize):
    if not 1 <= limit <= 100 or offset < 0:
        raise HttpError(422, "Invalid pagination")
    return {"total": query.count(), "items": [serialize(row) for row in query[offset:offset + limit]]}


@router.get("/students")
@audit_denials("students.read")
def list_students(request, search: str = "", programme_id: UUID = None, course_id: UUID = None,
                  academic_year_id: UUID = None, active: bool = None, limit: int = 50, offset: int = 0):
    member = students.authorize(request, "students.read")
    query = m.Student.objects.filter(tenant_id=member.tenant_id)
    if search:
        query = query.filter(Q(usn__icontains=search[:100]) | Q(student_name__icontains=search[:100]))
    if programme_id:
        query = query.filter(programme_id=programme_id)
    if course_id:
        query = query.filter(course_id=course_id)
    if academic_year_id:
        query = query.filter(academic_year_id=academic_year_id)
    if active is not None:
        query = query.filter(is_active=active)

    def serialize(row):
        students.validate_student(row, member.tenant_id, active=False)
        return students.student_data(row)

    return page(query.order_by("usn", "id"), limit, offset, serialize)


@router.post("/students")
@csrf_protect
@audit_denials("students.create")
def create_student(request, payload: ValuesIn):
    return students.student_data(students.create_student(request, payload.values))


@router.post("/students/{student_id}/correct")
@csrf_protect
@audit_denials("students.correct")
def correct_student(request, student_id: UUID, payload: CorrectionIn):
    return students.student_data(students.correct_student(request, student_id, payload.values,
                                                           payload.version, payload.reason))


@router.get("/students/{student_id}/history")
@audit_denials("students.history")
def student_history(request, student_id: UUID):
    member = students.authorize(request, "students.history", roles=students.ADMIN)
    student = students.owned(m.Student, member.tenant_id, student_id, "student")
    students.validate_student(student, member.tenant_id, active=False)
    return [{"id": str(r.id), "actor_id": str(r.actor_id), "reason": r.reason, "at": r.created_at,
             "before": r.before, "after": r.after}
            for r in m.StudentChange.objects.filter(tenant_id=member.tenant_id, student=student).order_by("created_at", "id")]


@router.post("/eligibilities")
@csrf_protect
@audit_denials("eligibility.review")
def review_eligibility(request, payload: EligibilityIn):
    record = registrations.set_eligibility(request, payload.student_id, payload.exam_id, payload.subject_id,
                                            payload.status, payload.reason, payload.version)
    return {"id": str(record.id), "status": record.status, "version": record.version}


@router.get("/eligibilities")
@audit_denials("eligibility.read")
def list_eligibilities(request, student_id: UUID = None, exam_id: UUID = None, subject_id: UUID = None,
                       limit: int = 50, offset: int = 0):
    member = students.authorize(request, "registrations.read")
    query = m.Eligibility.objects.filter(tenant_id=member.tenant_id, student__tenant_id=member.tenant_id,
                                         exam__tenant_id=member.tenant_id, subject__tenant_id=member.tenant_id)
    for key, value in (("student_id", student_id), ("exam_id", exam_id), ("subject_id", subject_id)):
        if value:
            query = query.filter(**{key: value})
    return page(query.order_by("-verified_at", "id"), limit, offset, lambda r: {
        "id": str(r.id), "student_id": str(r.student_id), "exam_id": str(r.exam_id),
        "subject_id": str(r.subject_id), "status": r.status, "version": r.version,
        "student_version": r.student_version})


@router.get("/registrations")
@audit_denials("registrations.read")
def list_registrations(request, search: str = "", student_id: UUID = None, exam_id: UUID = None,
                       subject_id: UUID = None, status: str = "", limit: int = 50, offset: int = 0):
    member = students.authorize(request, "registrations.read")
    query = m.ExamRegistration.objects.filter(tenant_id=member.tenant_id, student__tenant_id=member.tenant_id,
        exam__tenant_id=member.tenant_id, subject__tenant_id=member.tenant_id, eligibility__tenant_id=member.tenant_id)
    if search:
        query = query.filter(Q(student__usn__icontains=search[:100]) | Q(student__student_name__icontains=search[:100])
                             | Q(subject__code__icontains=search[:100]))
    for key, value in (("student_id", student_id), ("exam_id", exam_id), ("subject_id", subject_id)):
        if value:
            query = query.filter(**{key: value})
    if status:
        query = query.filter(status=status)
    return page(query.order_by("-created_at", "id"), limit, offset, registrations.registration_data)


@router.post("/registrations")
@csrf_protect
@audit_denials("registrations.create")
def create_registration(request, payload: RegistrationIn):
    reg = registrations.create_registration(request, payload.student_id, payload.exam_id, payload.subject_id, payload.status)
    return registrations.registration_data(reg)


@router.post("/registrations/{registration_id}/correct")
@csrf_protect
@audit_denials("registrations.correct")
def correct_registration(request, registration_id: UUID, payload: StatusIn):
    return registrations.registration_data(registrations.correct_registration(
        request, registration_id, status=payload.status, version=payload.version, reason=payload.reason))


@router.get("/registrations/{registration_id}/history")
@audit_denials("registrations.history")
def registration_history(request, registration_id: UUID):
    member = students.authorize(request, "registrations.history", roles=students.ADMIN)
    reg = students.owned(m.ExamRegistration, member.tenant_id, registration_id, "registration")
    registrations.registration_data(reg)  # Validate linked ownership before exposing history.
    return [{"id": str(r.id), "actor_id": str(r.actor_id), "reason": r.reason, "at": r.created_at,
             "before": r.before, "after": r.after}
            for r in m.RegistrationChange.objects.filter(tenant_id=member.tenant_id, registration=reg).order_by("created_at", "id")]


@router.post("/imports/preview")
@csrf_protect
@audit_denials("registrations.import_preview")
def preview(request, payload: PreviewIn):
    return imports.preview(request, payload.exam_id, payload.rows)


@router.post("/imports/preview-file")
@csrf_protect
@audit_denials("registrations.import_preview")
def preview_file(request, exam_id: Form[UUID], file: File[UploadedFile]):
    # Check permission before parsing an untrusted workbook.
    students.authorize(request, "registrations.import", roles=students.ADMIN)
    rows = imports.parse_workbook(file.read(5 * 1024 * 1024 + 1))
    return imports.preview(request, exam_id, rows)


@router.post("/imports/{batch_id}/commit")
@csrf_protect
@audit_denials("registrations.import_commit")
def commit(request, batch_id: UUID):
    return imports.commit(request, batch_id)


@router.get("/imports/template")
@audit_denials("registrations.template")
def template(request):
    students.authorize(request, "registrations.import", roles=students.ADMIN)
    content = imports.template_bytes()
    response = HttpResponse(content, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = 'attachment; filename="Exam_Registration_Template.xlsx"'
    return response