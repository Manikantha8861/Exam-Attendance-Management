import uuid

from django.conf import settings
from django.db import models


class RegistryRecord(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.ForeignKey("tenancy.Tenant", on_delete=models.PROTECT, related_name="%(app_label)s_%(class)s_records")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class ImmutableHistory(RegistryRecord):
    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("History cannot be modified")
        kwargs["force_insert"] = True
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("History cannot be deleted")


class Student(RegistryRecord):
    usn = models.CharField(max_length=40)
    student_name = models.CharField(max_length=180)
    student_email = models.EmailField(max_length=254, blank=True)
    department = models.CharField(max_length=180, blank=True)
    branch = models.CharField(max_length=180, blank=True)
    semester = models.PositiveSmallIntegerField(null=True, blank=True)
    academic_year = models.ForeignKey("academic.AcademicYear", on_delete=models.PROTECT, related_name="students")
    programme = models.ForeignKey("academic.Programme", on_delete=models.PROTECT, related_name="students")
    course = models.ForeignKey("academic.Course", on_delete=models.PROTECT, related_name="students", null=True, blank=True)
    is_active = models.BooleanField(default=True)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant","usn"], name="student_tenant_usn"),
            models.CheckConstraint(condition=models.Q(usn__regex=r"^[A-Z0-9][A-Z0-9._/-]*$"), name="student_usn_canonical"),
        ]


class StudentChange(ImmutableHistory):
    student = models.ForeignKey("Student", on_delete=models.PROTECT, related_name="changes")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="attendance_student_changes")
    reason = models.CharField(max_length=500)
    before = models.JSONField()
    after = models.JSONField()


class Eligibility(RegistryRecord):
    student = models.ForeignKey("Student", on_delete=models.PROTECT, related_name="eligibilities")
    exam = models.ForeignKey("academic.ExamSession", on_delete=models.PROTECT, related_name="eligibilities")
    subject = models.ForeignKey("academic.Subject", on_delete=models.PROTECT, related_name="eligibilities")
    status = models.CharField(max_length=32, choices=[("eligible", "Eligible"), ("ineligible", "Ineligible"), ("conditionally_eligible", "Conditionally eligible"), ("under_review", "Under review")])
    reason = models.CharField(max_length=500, blank=True)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="attendance_eligibilities")
    verified_at = models.DateTimeField()
    student_version = models.PositiveIntegerField()
    version = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant","student","exam","subject"], name="elig_student_exam_subject"),
        ]


class ExamRegistration(RegistryRecord):
    student = models.ForeignKey("Student", on_delete=models.PROTECT, related_name="registrations")
    exam = models.ForeignKey("academic.ExamSession", on_delete=models.PROTECT, related_name="registrations")
    subject = models.ForeignKey("academic.Subject", on_delete=models.PROTECT, related_name="registrations")
    eligibility = models.ForeignKey("Eligibility", on_delete=models.PROTECT, related_name="registrations")
    status = models.CharField(max_length=24, choices=[("registered", "Registered"), ("withdrawn", "Withdrawn"), ("cancelled", "Cancelled"), ("pending", "Pending")], default="registered")
    snapshot = models.JSONField(default=dict)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant","student","exam","subject"], name="reg_student_exam_subject"),
        ]


class RegistrationChange(ImmutableHistory):
    registration = models.ForeignKey("ExamRegistration", on_delete=models.PROTECT, related_name="changes")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="attendance_registration_changes")
    reason = models.CharField(max_length=500)
    before = models.JSONField()
    after = models.JSONField()


class ImportBatch(RegistryRecord):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="attendance_imports")
    exam = models.ForeignKey("academic.ExamSession", on_delete=models.PROTECT, related_name="registration_imports")
    rows = models.JSONField(default=list)
    status = models.CharField(max_length=16, default="preview")
    expires_at = models.DateTimeField()
    committed_at = models.DateTimeField(null=True, blank=True)
    result = models.JSONField(default=dict)