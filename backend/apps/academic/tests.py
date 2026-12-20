"""Authored for later isolated PostgreSQL verification; not run during Stage 3."""
from datetime import date, timedelta
from types import SimpleNamespace

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone
from ninja.errors import HttpError

from apps.identity.models import AccessSession, AuditEvent
from apps.tenancy.models import Membership, Tenant
from . import models as m
from . import services


class AcademicCatalogTests(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(name="Test college")
        self.other = Tenant.objects.create(name="Other test college")
        self.user = get_user_model().objects.create_user(username="catalog-test", password="test-only-password")
        Membership.objects.create(tenant=self.tenant, user=self.user, role=Membership.Role.EXAM_ADMIN,
                                  permissions=[services.READ_PERMISSION, services.WRITE_PERMISSION])
        self.access = AccessSession.objects.create(
            tenant=self.tenant, user=self.user, expires_at=timezone.now() + timedelta(minutes=30),
            step_up_at=timezone.now(), step_up_method="webauthn",
        )
        self.request = SimpleNamespace(user=self.user, headers={}, session={
            "attendance_tenant_id": str(self.tenant.id), "attendance_access_session": str(self.access.id),
        })
        self.reg = m.Regulation.objects.create(tenant=self.tenant, code="R1", name="Regulation",
                                                effective_from=date(2025, 1, 1))
        self.programme = m.Programme.objects.create(tenant=self.tenant, code="P1", name="Programme",
                                                   regulation=self.reg)
        self.course = m.Course.objects.create(tenant=self.tenant, code="C1", name="Course",
                                               programme=self.programme, regulation=self.reg, duration_terms=6)

    def subject(self, code=" cs-1 ", course=None):
        return services.create_record(self.request, "subjects", {
            "programme": str(self.programme.id), "course": str(course.id) if course else None,
            "code": code, "name": "Subject", "semester": 1,
        })

    def test_canonical_course_less_uniqueness_includes_inactive(self):
        subject = self.subject()
        self.assertEqual(subject.code, "CS-1")
        services.set_active(self.request, "subjects", subject.id, active=False, version=1, reason="Test deactivation")
        with self.assertRaises(HttpError):
            self.subject("CS-1")

    def test_course_specific_scope_and_explicit_resolution(self):
        no_course = self.subject()
        with_course = self.subject(course=self.course)
        self.assertEqual(services.resolve_subject(self.tenant.id, no_course.id,
                         programme_id=self.programme.id, course_id=None).id, no_course.id)
        with self.assertRaises(HttpError):
            services.resolve_subject(self.tenant.id, with_course.id,
                                     programme_id=self.programme.id, course_id=None)
        with self.assertRaises(HttpError):
            self.subject("CS-1", course=self.course)

    def test_database_rejects_duplicate_null_course(self):
        self.subject()
        with self.assertRaises(IntegrityError), transaction.atomic():
            m.Subject.objects.create(tenant=self.tenant, programme=self.programme, code="CS-1",
                                     name="Duplicate", semester=1)

    def test_cross_tenant_relationship_and_read_rejected(self):
        foreign_reg = m.Regulation.objects.create(tenant=self.other, code="R2", name="Other",
                                                  effective_from=date(2025, 1, 1))
        with self.assertRaises(HttpError):
            services.create_record(self.request, "programmes", {
                "code": "P2", "name": "Invalid", "regulation": str(foreign_reg.id),
            })
        subject = self.subject()
        with self.assertRaises(HttpError):
            services.resolve_subject(self.other.id, subject.id, programme_id=self.programme.id, course_id=None)

    def test_inactive_parent_blocks_selection(self):
        subject = self.subject()
        services.set_active(self.request, "programmes", self.programme.id, active=False, version=1,
                            reason="Test deactivation")
        with self.assertRaises(HttpError):
            services.resolve_subject(self.tenant.id, subject.id, programme_id=self.programme.id, course_id=None)
        self.assertEqual(services.available_subjects(self.request), [])

    def test_write_requires_fresh_step_up_and_permission(self):
        self.access.step_up_at = timezone.now() - timedelta(minutes=11)
        self.access.save(update_fields=["step_up_at"])
        with self.assertRaises(HttpError):
            self.subject()
        self.assertFalse(m.Subject.objects.exists())

    def test_audit_and_version_on_availability(self):
        subject = self.subject()
        updated = services.set_active(self.request, "subjects", subject.id, active=False, version=1,
                                      reason="Test deactivation")
        self.assertEqual(updated.version, 2)
        self.assertTrue(AuditEvent.objects.filter(action="academic.availability_changed",
                                                target_id=str(subject.id)).exists())
        with self.assertRaises(HttpError):
            services.set_active(self.request, "subjects", subject.id, active=True, version=1, reason="Stale update")

    def test_year_mapping_and_term_consistency(self):
        year = m.AcademicYear.objects.create(tenant=self.tenant, label="2025", starts_on=date(2025, 1, 1),
                                            ends_on=date(2025, 12, 31))
        subject = self.subject()
        with self.assertRaises(HttpError):
            services.resolve_subject(self.tenant.id, subject.id, programme_id=self.programme.id,
                                     course_id=None, academic_year_id=year.id)
        m.AcademicYearRegulation.objects.create(tenant=self.tenant, academic_year=year, regulation=self.reg)
        self.assertEqual(services.resolve_subject(self.tenant.id, subject.id,
                         programme_id=self.programme.id, course_id=None, academic_year_id=year.id).id, subject.id)

    def test_course_programme_mismatch_rejected(self):
        other_programme = m.Programme.objects.create(tenant=self.tenant, code="P2", name="Other programme",
                                                       regulation=self.reg)
        with self.assertRaises(HttpError):
            services.create_record(self.request, "subjects", {
                "programme": str(other_programme.id), "course": str(self.course.id),
                "code": "X1", "name": "Invalid", "semester": 1,
            })