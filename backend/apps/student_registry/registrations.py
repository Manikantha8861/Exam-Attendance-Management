from django.db import IntegrityError, transaction
from django.utils import timezone
from ninja.errors import HttpError

from apps.academic import models as academic, services as catalog
from apps.identity.audit import record_event
from . import models as m
from .students import ADMIN, REVIEWERS, authorize, owned, reason_text, validate_student

REG_STATUSES = {"registered", "withdrawn", "cancelled", "pending"}
ELIG_STATUSES = {"eligible", "ineligible", "conditionally_eligible", "under_review"}


def resolve_context(tenant_id, student_id, exam_id, subject_id):
    student = owned(m.Student, tenant_id, student_id, "student", active=True)
    validate_student(student, tenant_id)
    exam = owned(academic.ExamSession, tenant_id, exam_id, "examination", active=True)
    catalog.validate_relationships(exam, tenant_id)
    if student.academic_year_id != exam.academic_year_id or student.programme_id != exam.programme_id:
        raise HttpError(422, "Student does not belong to the examination academic scope")
    subject = owned(academic.Subject, tenant_id, subject_id, "subject", active=True)
    if subject.programme_id != student.programme_id or (subject.course_id and subject.course_id != student.course_id):
        raise HttpError(422, "Subject does not belong to the student's academic scope")
    catalog.resolve_subject(tenant_id, subject.id, programme_id=student.programme_id,
                            course_id=subject.course_id, academic_year_id=exam.academic_year_id,
                            term_id=exam.term_id)
    if student.semester is not None and student.semester != subject.semester:
        raise HttpError(422, "Subject semester does not match the student")
    return student, exam, subject


def current_eligibility(tenant_id, student, exam, subject):
    record = m.Eligibility.objects.filter(tenant_id=tenant_id, student=student, exam=exam, subject=subject).first()
    if not record or record.student_version != student.version:
        raise HttpError(422, "Current verified eligibility is required")
    return record


def set_eligibility(request, student_id, exam_id, subject_id, status, reason, version=None):
    if status not in ELIG_STATUSES:
        raise HttpError(422, "Invalid eligibility status")
    reason = reason_text(reason)
    with transaction.atomic():
        member = authorize(request, "registrations.eligibility", roles=REVIEWERS, write=True)
        student, exam, subject = resolve_context(member.tenant_id, student_id, exam_id, subject_id)
        record = m.Eligibility.objects.filter(tenant_id=member.tenant_id, student=student,
                                              exam=exam, subject=subject).first()
        before = None
        if record:
            if version != record.version:
                raise HttpError(409, "Eligibility changed; reload before reviewing")
            before = {"status": record.status, "version": record.version, "student_version": record.student_version}
            record.version += 1
        else:
            if version is not None:
                raise HttpError(409, "Eligibility does not exist")
            record = m.Eligibility(tenant_id=member.tenant_id, student=student, exam=exam, subject=subject)
        record.status = status
        record.reason = reason
        record.student_version = student.version
        record.verified_by = request.user
        record.verified_at = timezone.now()
        record.save()
        record_event(action="eligibility.reviewed", outcome="success", actor=request.user, tenant=member.tenant,
                     target_type="Eligibility", target_id=record.id, reason=reason,
                     context={"before": before, "after": {"status": status, "version": record.version,
                                                          "student_version": student.version}})
        return record


def validate_registration(tenant_id, student_id, exam_id, subject_id, status):
    if status not in REG_STATUSES:
        raise HttpError(422, "Invalid registration status")
    student, exam, subject = resolve_context(tenant_id, student_id, exam_id, subject_id)
    eligibility = current_eligibility(tenant_id, student, exam, subject)
    if status == "registered" and eligibility.status != "eligible":
        raise HttpError(422, "Student is not verified eligible for this subject")
    return student, exam, subject, eligibility


def registration_data(reg):
    if (any(obj.tenant_id != reg.tenant_id for obj in (reg.student, reg.exam, reg.subject, reg.eligibility))
            or reg.eligibility.student_id != reg.student_id or reg.eligibility.exam_id != reg.exam_id
            or reg.eligibility.subject_id != reg.subject_id):
        raise HttpError(409, "Registration relationships require review")
    try:
        validate_registration(reg.tenant_id, reg.student_id, reg.exam_id, reg.subject_id, "registered")
        currently_eligible = True
    except HttpError:
        currently_eligible = False
    return {"id": str(reg.id), "student_id": str(reg.student_id), "exam_id": str(reg.exam_id),
            "subject_id": str(reg.subject_id), "eligibility_id": str(reg.eligibility_id),
            "status": reg.status, "version": reg.version, "snapshot": reg.snapshot,
            "currently_eligible": currently_eligible}


def create_registration(request, student_id, exam_id, subject_id, status="registered"):
    try:
        with transaction.atomic():
            member = authorize(request, "registrations.write", roles=ADMIN, write=True)
            student, exam, subject, eligibility = validate_registration(
                member.tenant_id, student_id, exam_id, subject_id, status)
            if m.ExamRegistration.objects.filter(tenant_id=member.tenant_id, student=student,
                                                  exam=exam, subject=subject).exists():
                raise HttpError(409, "Registration already exists; use the correction workflow")
            snapshot = {"usn": student.usn, "student_name": student.student_name,
                        "student_version": student.version, "academic_year_id": str(exam.academic_year_id),
                        "programme_id": str(student.programme_id),
                        "course_id": str(student.course_id) if student.course_id else None,
                        "exam_name": exam.name, "subject_code": subject.code, "subject_name": subject.name,
                        "eligibility_status": eligibility.status, "eligibility_version": eligibility.version}
            reg = m.ExamRegistration.objects.create(tenant_id=member.tenant_id, student=student, exam=exam,
                subject=subject, eligibility=eligibility, status=status, snapshot=snapshot)
            record_event(action="registration.created", outcome="success", actor=request.user, tenant=member.tenant,
                         target_type="ExamRegistration", target_id=reg.id, context={"status": status})
            return reg
    except IntegrityError:
        raise HttpError(409, "Registration conflicts with an existing record") from None


def correct_registration(request, registration_id, *, status, version, reason):
    reason = reason_text(reason)
    if status not in REG_STATUSES:
        raise HttpError(422, "Invalid registration status")
    with transaction.atomic():
        member = authorize(request, "registrations.correct", roles=ADMIN, write=True)
        reg = owned(m.ExamRegistration, member.tenant_id, registration_id, "registration")
        if reg.version != version:
            raise HttpError(409, "Registration changed; reload before correcting")
        if status == "registered":
            _, _, _, eligibility = validate_registration(member.tenant_id, reg.student_id, reg.exam_id,
                                                          reg.subject_id, status)
            if eligibility.id != reg.eligibility_id:
                raise HttpError(409, "Registration eligibility relationship changed")
        before = registration_data(reg)
        reg.status = status
        reg.version += 1
        reg.save(update_fields=["status", "version", "updated_at"])
        after = registration_data(reg)
        after["eligibility_version_at_change"] = reg.eligibility.version
        after["eligibility_status_at_change"] = reg.eligibility.status
        m.RegistrationChange.objects.create(tenant_id=member.tenant_id, registration=reg, actor=request.user,
                                            reason=reason, before=before, after=after)
        record_event(action="registration.corrected", outcome="success", actor=request.user, tenant=member.tenant,
                     target_type="ExamRegistration", target_id=reg.id, reason=reason,
                     context={"before_status": before["status"], "after_status": status, "version": reg.version})
        return reg