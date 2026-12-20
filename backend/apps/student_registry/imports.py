"""Bounded workbook preview and transactional, server-authoritative commit."""
import io
import re
import zipfile
from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from ninja.errors import HttpError
from openpyxl import load_workbook

from apps.academic import models as academic, services as catalog
from apps.identity.audit import record_event
from . import models as m
from .registrations import REG_STATUSES, resolve_context, validate_registration, create_registration
from .students import ADMIN, authorize, normalize_usn, owned, parse_id

MAX_ROWS = 500
FIELDS = {"row_number", "usn", "student_id", "subject_code", "subject_id", "subject_name", "exam_code",
          "exam_name", "semester", "registration_status", "eligibility_status", "eligibility_reason"}
HEADERS = {
    "usn": "usn", "studentusn": "usn", "rollno": "usn", "candidateusn": "usn",
    "examcode": "exam_code", "examid": "exam_code", "examname": "exam_name", "examination": "exam_name",
    "exam": "exam_name", "examinationseries": "exam_name", "subjectcode": "subject_code",
    "coursecode": "subject_code", "papercode": "subject_code", "subjectname": "subject_name",
    "coursename": "subject_name", "papername": "subject_name", "subject": "subject_name",
    "subjectid": "subject_id", "semester": "semester", "sem": "semester",
    "registrationstatus": "registration_status", "regstatus": "registration_status",
    "status": "registration_status", "eligibilitystatus": "eligibility_status",
    "eligibility": "eligibility_status", "eligibilityreason": "eligibility_reason", "remarks": "eligibility_reason",
}


def parse_workbook(content):
    if len(content) > 5 * 1024 * 1024:
        raise HttpError(422, "Workbook exceeds 5 MB")
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            entries = archive.infolist()
            if len(entries) > 2000 or sum(item.file_size for item in entries) > 20 * 1024 * 1024:
                raise HttpError(422, "Workbook exceeds safe expansion limits")
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=False, keep_links=False)
    except HttpError:
        raise
    except Exception:
        raise HttpError(422, "Invalid XLSX workbook") from None
    try:
        sheet = next((s for s in workbook.worksheets if "registration" in s.title.lower().replace(" ", "")),
                     workbook.active)
        if (sheet.max_column or 0) > 24 or (sheet.max_row or 0) > MAX_ROWS + 1:
            raise HttpError(422, "Workbook exceeds row or column limits")
        iterator = sheet.iter_rows()
        header = next(iterator, None)
        if not header:
            raise HttpError(422, "Workbook has no header")
        columns = {}
        for index, cell in enumerate(header):
            key = re.sub(r"[^a-z0-9]", "", str(cell.value or "").lower())
            field = HEADERS.get(key)
            if key and not field:
                raise HttpError(422, "Unknown workbook column")
            if field:
                if field in columns.values():
                    raise HttpError(422, "Duplicate workbook column")
                columns[index] = field
        if not {"usn", "subject_code"} <= set(columns.values()):
            raise HttpError(422, "USN and Subject Code columns are required")
        rows = []
        for number, cells in enumerate(iterator, 2):
            if number > MAX_ROWS + 1 or len(cells) > 24:
                raise HttpError(422, "Workbook exceeds row or column limits")
            if any(cell.value is not None and i not in columns for i, cell in enumerate(cells)):
                raise HttpError(422, f"Data in an unrecognized column (row {number})")
            if any(cell.data_type == "f" for cell in cells):
                raise HttpError(422, f"Formulas are not accepted (row {number})")
            if any(field in {"usn", "subject_code"} and index < len(cells) and cells[index].value is not None
                   and not isinstance(cells[index].value, str) for index, field in columns.items()):
                raise HttpError(422, f"USN and Subject Code must be text (row {number})")
            row = {field: str(cells[index].value or "").strip()
                   for index, field in columns.items() if index < len(cells)}
            if any(row.values()):
                rows.append({"row_number": number, **row})
        return rows
    except HttpError:
        raise
    except Exception:
        raise HttpError(422, "Invalid worksheet data") from None
    finally:
        workbook.close()


def _shape(row, number):
    if not isinstance(row, dict) or set(row) - FIELDS:
        raise HttpError(422, "Unknown import fields")
    result = {}
    for key, value in row.items():
        if key == "row_number":
            if not isinstance(value, int) or isinstance(value, bool) or value < 1:
                raise HttpError(422, "Invalid row number")
            result[key] = value
        elif value is None:
            result[key] = ""
        elif isinstance(value, str) and len(value) <= 500:
            result[key] = value.strip()
        else:
            raise HttpError(422, "Invalid import field")
    result.setdefault("row_number", number)
    return result


def validate_row(tenant_id, exam, row, *, pinned=None):
    usn = normalize_usn(row.get("usn", ""))
    student = m.Student.objects.filter(tenant_id=tenant_id, usn=usn, is_active=True).first()
    if not student:
        raise HttpError(422, "Active student not found for USN")
    selected_student = pinned.get("student_id") if pinned else row.get("student_id")
    if selected_student and parse_id(selected_student, "student") != student.id:
        raise HttpError(422, "Student identity changed or does not match USN")
    if row.get("exam_name") and row["exam_name"].casefold() != exam.name.casefold():
        raise HttpError(422, "Exam name does not match the selected examination")
    code = catalog.normalize_code(row.get("subject_code", ""))
    selected_subject = pinned.get("subject_id") if pinned else row.get("subject_id")
    if selected_subject:
        subject = owned(academic.Subject, tenant_id, selected_subject, "subject", active=True)
        if subject.code != code:
            raise HttpError(422, "Selected Subject does not match the workbook code")
    else:
        candidates = list(academic.Subject.objects.filter(tenant_id=tenant_id, programme_id=student.programme_id,
            code=code, is_active=True).filter(
            Q(course_id=student.course_id) | Q(course__isnull=True)))
        valid = []
        for candidate in candidates:
            try:
                resolve_context(tenant_id, student.id, exam.id, candidate.id)
            except HttpError:
                continue
            valid.append(candidate)
        if not valid:
            raise HttpError(422, "No applicable Subject in the selected academic scope")
        if len(valid) != 1:
            raise HttpError(422, "Subject is ambiguous; select its ID explicitly")
        subject = valid[0]
    status = row.get("registration_status", "").lower().replace(" ", "_") or "registered"
    if status not in REG_STATUSES:
        raise HttpError(422, "Invalid registration status")
    _, _, _, eligibility = validate_registration(tenant_id, student.id, exam.id, subject.id, status)
    if row.get("subject_name") and row["subject_name"].casefold() != subject.name.casefold():
        raise HttpError(422, "Subject name does not match the catalog")
    if row.get("semester"):
        match = re.fullmatch(r"(?:semester\s*|sem\s*)?(\d+)", row["semester"], re.IGNORECASE)
        if not match or int(match.group(1)) != subject.semester:
            raise HttpError(422, "Semester does not match the Subject")
    requested = row.get("eligibility_status", "").lower().replace("-", "_").replace(" ", "_")
    if requested and requested != eligibility.status:
        raise HttpError(422, "Workbook eligibility differs from the verified record")
    if m.ExamRegistration.objects.filter(tenant_id=tenant_id, student=student, exam=exam, subject=subject).exists():
        raise HttpError(409, "Registration already exists; use the correction workflow")
    return {"student_id": str(student.id), "subject_id": str(subject.id), "student_version": student.version,
            "subject_version": subject.version, "exam_version": exam.version,
            "eligibility_id": str(eligibility.id), "eligibility_version": eligibility.version, "status": status}


def preview(request, exam_id, rows):
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_ROWS:
        raise HttpError(422, "Provide 1–500 rows")
    with transaction.atomic():
        member = authorize(request, "registrations.import", roles=ADMIN, write=True)
        authorize(request, "registrations.write", roles=ADMIN, write=True)
        exam = owned(academic.ExamSession, member.tenant_id, exam_id, "examination", active=True)
        catalog.validate_relationships(exam, member.tenant_id)
        result, seen, numbers = [], set(), set()
        for index, raw in enumerate(rows, 2):
            item = {"input": {}, "resolved": None, "errors": []}
            try:
                row = _shape(raw, index)
                item["input"] = row
                if row["row_number"] in numbers:
                    raise HttpError(422, "Duplicate row number")
                numbers.add(row["row_number"])
                resolved = validate_row(member.tenant_id, exam, row)
                key = (resolved["student_id"], resolved["subject_id"])
                if key in seen:
                    raise HttpError(409, "Duplicate registration in workbook")
                seen.add(key)
                item["resolved"] = resolved
            except HttpError as exc:
                item["errors"] = [str(exc)]
            result.append(item)
        batch = m.ImportBatch.objects.create(tenant_id=member.tenant_id, actor=request.user, exam=exam,
            rows=result, expires_at=timezone.now() + timedelta(minutes=15))
        record_event(action="registration.import_preview", outcome="success", actor=request.user,
                     tenant=member.tenant, target_type="ImportBatch", target_id=batch.id,
                     context={"rows": len(result), "invalid": sum(bool(r["errors"]) for r in result)})
        return {"batch_id": str(batch.id), "rows": result, "expires_at": batch.expires_at}


def commit(request, batch_id):
    with transaction.atomic():
        member = authorize(request, "registrations.import", roles=ADMIN, write=True)
        authorize(request, "registrations.write", roles=ADMIN, write=True)
        batch = m.ImportBatch.objects.select_for_update().filter(
            tenant_id=member.tenant_id, actor=request.user, id=parse_id(batch_id, "batch")).first()
        if not batch:
            raise HttpError(404, "Import batch not found")
        if batch.status == "committed":
            return batch.result
        if batch.status != "preview" or batch.expires_at <= timezone.now():
            raise HttpError(409, "Preview expired; create a new preview")
        if not batch.rows or any(row["errors"] or not row["resolved"] for row in batch.rows):
            raise HttpError(422, "Correct all rows and preview again")
        exam = owned(academic.ExamSession, member.tenant_id, batch.exam_id, "examination", active=True)
        catalog.validate_relationships(exam, member.tenant_id)
        for item in batch.rows:
            current = validate_row(member.tenant_id, exam, item["input"], pinned=item["resolved"])
            if current != item["resolved"]:
                raise HttpError(409, "Academic or eligibility data changed; preview again")
        for item in batch.rows:
            resolved = item["resolved"]
            create_registration(request, resolved["student_id"], exam.id, resolved["subject_id"], resolved["status"])
        batch.status = "committed"
        batch.committed_at = timezone.now()
        batch.result = {"batch_id": str(batch.id), "created": len(batch.rows)}
        batch.save(update_fields=["status", "committed_at", "result", "updated_at"])
        record_event(action="registration.import_committed", outcome="success", actor=request.user,
                     tenant=member.tenant, target_type="ImportBatch", target_id=batch.id, context=batch.result)
        return batch.result

def template_bytes():
    from openpyxl import Workbook
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Exam Registration"
    sheet.append(["USN", "Exam Code", "Exam Name", "Subject Code", "Subject Name", "Semester",
                  "Registration Status", "Eligibility Status", "Eligibility Reason", "Subject ID"])
    sheet.freeze_panes = "A2"
    buffer = io.BytesIO()
    workbook.save(buffer)
    workbook.close()
    return buffer.getvalue()