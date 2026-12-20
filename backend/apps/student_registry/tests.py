"""Stage 4 cases for later authorized isolated PostgreSQL verification."""
from datetime import date, timedelta
from types import SimpleNamespace

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from ninja.errors import HttpError

from apps.academic import models as a
from apps.identity.models import AccessSession, AuditEvent
from apps.tenancy.models import Membership, Tenant
from . import imports, models as m, registrations as r, students as s


class RegistryTests(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(name="Test college")
        self.other = Tenant.objects.create(name="Other college")
        self.user = get_user_model().objects.create_user(username="registry-test", password="test-only")
        permissions = ["students.read", "students.write", "students.correct", "students.history",
                       "registrations.read", "registrations.write", "registrations.correct",
                       "registrations.history", "registrations.eligibility", "registrations.import"]
        self.member = Membership.objects.create(tenant=self.tenant, user=self.user,
            role=Membership.Role.EXAM_ADMIN, permissions=permissions)
        self.access = AccessSession.objects.create(tenant=self.tenant, user=self.user,
            expires_at=timezone.now() + timedelta(minutes=30), step_up_at=timezone.now(),
            step_up_method="webauthn")
        self.request = SimpleNamespace(user=self.user, headers={}, session={
            "attendance_tenant_id": str(self.tenant.id), "attendance_access_session": str(self.access.id)})
        self.year = a.AcademicYear.objects.create(tenant=self.tenant, label="2025",
            starts_on=date(2025, 1, 1), ends_on=date(2025, 12, 31))
        self.reg = a.Regulation.objects.create(tenant=self.tenant, code="R1", name="Regulation",
                                                 effective_from=date(2025, 1, 1))
        a.AcademicYearRegulation.objects.create(tenant=self.tenant, academic_year=self.year, regulation=self.reg)
        self.term = a.Term.objects.create(tenant=self.tenant, academic_year=self.year, name="Term",
            sequence=1, starts_on=date(2025, 1, 1), ends_on=date(2025, 6, 30))
        self.programme = a.Programme.objects.create(tenant=self.tenant, code="P1", name="Programme", regulation=self.reg)
        self.course = a.Course.objects.create(tenant=self.tenant, programme=self.programme,
                                               regulation=self.reg, code="C1", name="Course", duration_terms=6)
        self.subject = a.Subject.objects.create(tenant=self.tenant, programme=self.programme, course=self.course,
                                                 code="S1", name="Subject", semester=1)
        self.exam = a.ExamSession.objects.create(tenant=self.tenant, academic_year=self.year, programme=self.programme,
            term=self.term, name="Exam", starts_at=timezone.now(), ends_at=timezone.now() + timedelta(hours=2))
        self.student = s.create_student(self.request, {"usn": " test-001 ", "student_name": "Test Student",
            "academic_year": str(self.year.id), "programme": str(self.programme.id),
            "course": str(self.course.id), "semester": 1})

    def eligible(self):
        return r.set_eligibility(self.request, self.student.id, self.exam.id, self.subject.id,
                                 "eligible", "Verified test eligibility")

    def row(self):
        return {"usn": "TEST-001", "subject_code": "S1", "exam_name": "Exam", "semester": "Semester 1"}

    def test_duplicate_student_and_registration(self):
        with self.assertRaises(HttpError):
            s.create_student(self.request, {"usn": "TEST-001", "student_name": "Duplicate",
                "academic_year": str(self.year.id), "programme": str(self.programme.id)})
        self.eligible()
        r.create_registration(self.request, self.student.id, self.exam.id, self.subject.id)
        with self.assertRaises(HttpError):
            r.create_registration(self.request, self.student.id, self.exam.id, self.subject.id)

    def test_no_registration_without_verified_eligibility(self):
        with self.assertRaises(HttpError):
            r.create_registration(self.request, self.student.id, self.exam.id, self.subject.id)
        r.set_eligibility(self.request, self.student.id, self.exam.id, self.subject.id,
                          "ineligible", "Verified test restriction")
        with self.assertRaises(HttpError):
            r.create_registration(self.request, self.student.id, self.exam.id, self.subject.id)
        self.assertFalse(m.ExamRegistration.objects.exists())

    def test_student_correction_requires_new_eligibility(self):
        self.eligible()
        s.correct_student(self.request, self.student.id, {"student_name": "Corrected Student"},
                          self.student.version, "Correct test name")
        self.assertTrue(m.StudentChange.objects.filter(student=self.student).exists())
        with self.assertRaises(HttpError):
            r.create_registration(self.request, self.student.id, self.exam.id, self.subject.id)

    def test_preview_revalidates_on_commit(self):
        eligibility = self.eligible()
        batch = imports.preview(self.request, self.exam.id, [self.row()])
        r.set_eligibility(self.request, self.student.id, self.exam.id, self.subject.id,
                          "ineligible", "Changed test eligibility", eligibility.version)
        with self.assertRaises(HttpError):
            imports.commit(self.request, batch["batch_id"])
        self.assertFalse(m.ExamRegistration.objects.exists())

    def test_import_idempotency_and_audit(self):
        self.eligible()
        batch = imports.preview(self.request, self.exam.id, [self.row()])
        result = imports.commit(self.request, batch["batch_id"])
        self.assertEqual(result, imports.commit(self.request, batch["batch_id"]))
        self.assertEqual(m.ExamRegistration.objects.count(), 1)
        self.assertTrue(AuditEvent.objects.filter(action="registration.import_committed").exists())

    def test_duplicate_rows_and_client_validity_are_rejected(self):
        self.eligible()
        batch = imports.preview(self.request, self.exam.id, [self.row(), self.row()])
        self.assertTrue(batch["rows"][1]["errors"])
        with self.assertRaises(HttpError):
            imports.commit(self.request, batch["batch_id"])
        bad = imports.preview(self.request, self.exam.id, [{**self.row(), "is_valid": True}])
        self.assertTrue(bad["rows"][0]["errors"])

    def test_ambiguous_subject_requires_explicit_selection(self):
        other_subject = a.Subject.objects.create(tenant=self.tenant, programme=self.programme,
                                                  code="S1", name="General", semester=1)
        self.eligible()
        batch = imports.preview(self.request, self.exam.id, [self.row()])
        self.assertTrue(batch["rows"][0]["errors"])
        selected = imports.preview(self.request, self.exam.id, [{**self.row(), "subject_id": str(self.subject.id)}])
        self.assertFalse(selected["rows"][0]["errors"])
        self.assertNotEqual(other_subject.id, self.subject.id)

    def test_cross_tenant_and_stale_step_up_denied(self):
        foreign = a.AcademicYear.objects.create(tenant=self.other, label="Other",
            starts_on=date(2025, 1, 1), ends_on=date(2025, 12, 31))
        with self.assertRaises(HttpError):
            s.create_student(self.request, {"usn": "OTHER", "student_name": "Other",
                "academic_year": str(foreign.id), "programme": str(self.programme.id)})
        self.access.step_up_at = timezone.now() - timedelta(minutes=11)
        self.access.save(update_fields=["step_up_at"])
        with self.assertRaises(HttpError):
            self.eligible()

    def test_registration_correction_preserves_snapshot(self):
        self.eligible()
        reg = r.create_registration(self.request, self.student.id, self.exam.id, self.subject.id)
        snapshot = dict(reg.snapshot)
        r.correct_registration(self.request, reg.id, status="withdrawn", version=reg.version,
                               reason="Authorized test withdrawal")
        reg.refresh_from_db()
        self.assertEqual(reg.snapshot, snapshot)
        self.assertTrue(m.RegistrationChange.objects.filter(registration=reg).exists())

    def test_template_and_formula_rejection(self):
        import io
        from openpyxl import Workbook
        rows = imports.parse_workbook(imports.template_bytes())
        self.assertEqual(rows, [])
        book = Workbook()
        sheet = book.active
        sheet.append(["USN", "Subject Code"])
        sheet.append(["TEST-001", "=1+1"])
        data = io.BytesIO()
        book.save(data)
        with self.assertRaises(HttpError):
            imports.parse_workbook(data.getvalue())