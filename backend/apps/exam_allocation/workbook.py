import io
import re
import zipfile

from ninja.errors import HttpError
from openpyxl import load_workbook

from apps.student_registry import models as registry
from apps.student_registry.students import owned
from .models import ExamRoom


def workbook_rows(content, tenant_id):
    if len(content) > 5 * 1024 * 1024:
        raise HttpError(422, "Workbook exceeds 5 MB")
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            entries = archive.infolist()
            if len(entries) > 2000 or sum(x.file_size for x in entries) > 20 * 1024 * 1024:
                raise HttpError(422, "Workbook expansion exceeds limits")
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=False, keep_links=False)
    except HttpError:
        raise
    except Exception:
        raise HttpError(422, "Invalid XLSX workbook") from None
    try:
        sheet = workbook.active
        if not sheet or (sheet.max_row or 0) > 501 or (sheet.max_column or 0) > 10:
            raise HttpError(422, "Workbook exceeds 500 rows or 10 columns")
        it = sheet.iter_rows()
        header = next(it, None)
        if not header:
            raise HttpError(422, "Workbook is empty")
        aliases = {"registrationid": "registration_id", "examroomid": "exam_room_id",
                   "seat": "seat", "seatnumber": "seat"}
        columns = {}
        for i, cell in enumerate(header):
            key = re.sub(r"[^a-z0-9]", "", str(cell.value or "").lower())
            if key:
                field = aliases.get(key)
                if not field or field in columns.values():
                    raise HttpError(422, "Unknown or duplicate workbook header")
                columns[i] = field
        if set(columns.values()) != {"registration_id", "exam_room_id", "seat"}:
            raise HttpError(422, "Workbook requires Registration ID, Exam Room ID and Seat")
        rows, errors = [], []
        for number, cells in enumerate(it, 2):
            if not any(c.value is not None for c in cells):
                continue
            try:
                if any(c.data_type == "f" for c in cells):
                    raise HttpError(422, "Formula cells are not accepted")
                if any(c.value is not None and i not in columns for i, c in enumerate(cells)):
                    raise HttpError(422, "Data in an unknown column")
                values = {field: cells[i].value for i, field in columns.items()}
                seat = values["seat"]
                if isinstance(seat, bool) or not isinstance(seat, int):
                    raise HttpError(422, "Seat must be a whole number")
                registration = owned(registry.ExamRegistration, tenant_id, values["registration_id"], "registration")
                room = owned(ExamRoom, tenant_id, values["exam_room_id"], "exam room")
                rows.append({"registration_id": str(registration.id), "exam_room_id": str(room.id), "seat": seat})
            except HttpError as exc:
                errors.append({"row": number, "message": str(exc)})
        return rows, errors
    except HttpError:
        raise
    except Exception:
        raise HttpError(422, "Invalid worksheet") from None
    finally:
        workbook.close()

def legacy_rows(content, tenant_id, mappings):
    """Resolve the verified legacy template using explicit per-row selections."""
    from apps.student_registry.students import normalize_usn
    from apps.academic.services import normalize_code
    if len(content) > 5 * 1024 * 1024 or not isinstance(mappings, dict) or len(mappings) > 500:
        raise HttpError(422, "Invalid workbook or mappings")
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            entries = archive.infolist()
            if len(entries) > 2000 or sum(item.file_size for item in entries) > 20 * 1024 * 1024:
                raise HttpError(422, "Workbook expansion exceeds limits")
        book = load_workbook(io.BytesIO(content), read_only=True, data_only=False, keep_links=False)
    except HttpError:
        raise
    except Exception:
        raise HttpError(422, "Invalid XLSX workbook") from None
    try:
        sheet = book["Exam Student Allocation"] if "Exam Student Allocation" in book.sheetnames else (
            book["Student_Exam_Configuration"] if "Student_Exam_Configuration" in book.sheetnames else book.active)
        if not sheet or (sheet.max_row or 0) > 501 or (sheet.max_column or 0) > 25:
            raise HttpError(422, "Workbook exceeds row or column limits")
        it = sheet.iter_rows()
        header = next(it, None)
        if not header:
            raise HttpError(422, "Workbook is empty")
        names = [re.sub(r"[^a-z0-9]", "", str(c.value or "").lower()) for c in header]
        required = ["usn", "subjectcode", "room", "bench", "seat"]
        if any(names.count(item) != 1 for item in required):
            raise HttpError(422, "Legacy template requires USN, Subject Code, Room, Bench and Seat")
        rows, errors, legacy_seats = [], [], set()
        for number, cells in enumerate(it, 2):
            if not any(c.value is not None for c in cells):
                continue
            try:
                if any(c.data_type == "f" for c in cells):
                    raise HttpError(422, "Formula cells are not accepted")
                unsupported_scope_fields = {
                    "examdate", "date", "examinationdate", "examdatetime", "examdateandtime",
                    "examinationdatetime", "examinationdateandtime", "datetime",
                    "starttime", "examstarttime", "time", "examinationstarttime", "start",
                    "endtime", "examendtime", "examinationendtime", "end",
                    "session", "examsession", "slot", "batch",
                }
                if any(name in unsupported_scope_fields and cell.value not in (None, "")
                       for name, cell in zip(names, cells)):
                    raise HttpError(422, "Legacy exam date/time and session need authoritative mapping before import")
                selection = mappings.get(str(number))
                if not isinstance(selection, dict) or set(selection) != {"registration_id", "exam_room_id", "seat"}:
                    raise HttpError(422, "Explicit registration, exam room and numbered seat selection required")
                if any(not isinstance(cells[names.index(k)].value, str) for k in required):
                    raise HttpError(422, "Legacy identifiers, bench and seat must be text")
                reg = owned(registry.ExamRegistration, tenant_id, selection["registration_id"], "registration")
                room = owned(ExamRoom, tenant_id, selection["exam_room_id"], "exam room")
                if reg.student.tenant_id != tenant_id or reg.subject.tenant_id != tenant_id or room.room.tenant_id != tenant_id:
                    raise HttpError(422, "Related ownership is inconsistent")
                if normalize_usn(cells[names.index("usn")].value) != reg.student.usn:
                    raise HttpError(422, "Selected registration does not match workbook USN")
                if normalize_code(cells[names.index("subjectcode")].value) != reg.subject.code:
                    raise HttpError(422, "Selected registration does not match workbook Subject")
                if cells[names.index("room")].value.strip().upper() != room.room.code:
                    raise HttpError(422, "Selected room does not match workbook room code")
                if reg.exam_id != room.exam_id:
                    raise HttpError(422, "Selected room and registration are in different examinations")
                side = cells[names.index("seat")].value.strip().lower()
                bench = cells[names.index("bench")].value.strip().upper()
                if side not in {"left", "right"} or not bench:
                    raise HttpError(422, "Legacy bench and Left/Right seat are required")
                legacy_key = (str(room.id), bench, side)
                if legacy_key in legacy_seats:
                    raise HttpError(409, "Duplicate legacy bench and seat")
                seat = selection["seat"]
                if not isinstance(seat, int) or isinstance(seat, bool) or seat < 1:
                    raise HttpError(422, "Select a positive numbered seat")
                legacy_seats.add(legacy_key)
                rows.append({"registration_id": str(reg.id), "exam_room_id": str(room.id), "seat": seat})
            except HttpError as exc:
                errors.append({"row": number, "message": str(exc)})
        return rows, errors
    except HttpError:
        raise
    except Exception:
        raise HttpError(422, "Invalid legacy worksheet") from None
    finally:
        book.close()