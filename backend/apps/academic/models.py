import uuid

from django.db import models


class AcademicRecord(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.ForeignKey("tenancy.Tenant", on_delete=models.PROTECT, related_name="%(app_label)s_%(class)s_records")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=True)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        abstract = True


class AcademicYear(AcademicRecord):
    label = models.CharField(max_length=32)
    starts_on = models.DateField()
    ends_on = models.DateField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant","label"], name="acad_year_tenant_label"),
        ]


class Regulation(AcademicRecord):
    code = models.CharField(max_length=32)
    name = models.CharField(max_length=180)
    effective_from = models.DateField()
    effective_to = models.DateField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant","code"], name="acad_reg_tenant_code"),
        ]


class AcademicYearRegulation(AcademicRecord):
    academic_year = models.ForeignKey("AcademicYear", on_delete=models.PROTECT, related_name="regulation_mappings")
    regulation = models.ForeignKey("Regulation", on_delete=models.PROTECT, related_name="year_mappings")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant","academic_year","regulation"], name="acad_year_reg_unique"),
        ]


class Term(AcademicRecord):
    academic_year = models.ForeignKey("AcademicYear", on_delete=models.PROTECT, related_name="terms")
    name = models.CharField(max_length=80)
    sequence = models.DecimalField(max_digits=5, decimal_places=1)
    starts_on = models.DateField()
    ends_on = models.DateField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["academic_year","sequence"], name="acad_term_year_sequence"),
        ]


class Programme(AcademicRecord):
    code = models.CharField(max_length=32)
    name = models.CharField(max_length=180)
    regulation = models.ForeignKey("Regulation", on_delete=models.PROTECT, related_name="programmes")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant","code"], name="acad_prog_tenant_code"),
        ]


class Course(AcademicRecord):
    programme = models.ForeignKey("Programme", on_delete=models.PROTECT, related_name="courses")
    regulation = models.ForeignKey("Regulation", on_delete=models.PROTECT, related_name="courses")
    code = models.CharField(max_length=32)
    name = models.CharField(max_length=180)
    duration_terms = models.PositiveSmallIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant","code"], name="acad_course_tenant_code"),
        ]


class Subject(AcademicRecord):
    class Availability(models.TextChoices):
        REGULAR = "regular", "Regular"
        BACKLOG = "backlog", "Backlog"
        SUPPLEMENTARY = "supplementary", "Supplementary"
        CARRY_FORWARD = "carry_forward", "Carry forward"
        EQUIVALENT = "equivalent", "Equivalent"

    programme = models.ForeignKey("Programme", on_delete=models.PROTECT, related_name="subjects")
    course = models.ForeignKey("Course", on_delete=models.PROTECT, related_name="subjects", null=True, blank=True)
    source_academic_year = models.ForeignKey("AcademicYear", on_delete=models.PROTECT, related_name="source_subjects", null=True, blank=True)
    source_term = models.ForeignKey("Term", on_delete=models.PROTECT, related_name="source_subjects", null=True, blank=True)
    code = models.CharField(max_length=32)
    name = models.CharField(max_length=180)
    semester = models.PositiveSmallIntegerField()
    availability_type = models.CharField(max_length=24, choices=Availability.choices, default=Availability.REGULAR)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant","programme","course","code"], name="acad_subj_course_code", condition=models.Q(course__isnull=False)),
            models.UniqueConstraint(fields=["tenant","programme","code"], name="acad_subj_no_course_code", condition=models.Q(course__isnull=True)),
            models.CheckConstraint(condition=models.Q(code__regex=r"^[A-Z0-9][A-Z0-9._/-]*$"), name="acad_subj_code_canonical"),
        ]


class ExamSession(AcademicRecord):
    academic_year = models.ForeignKey("AcademicYear", on_delete=models.PROTECT, related_name="exam_sessions")
    programme = models.ForeignKey("Programme", on_delete=models.PROTECT, related_name="exam_sessions")
    term = models.ForeignKey("Term", on_delete=models.PROTECT, related_name="exam_sessions")
    name = models.CharField(max_length=120)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant","academic_year","programme","name"], name="acad_exam_scope_name"),
        ]