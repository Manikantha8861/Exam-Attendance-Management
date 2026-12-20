import uuid

from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = [("academic", "0001_initial"), ("tenancy", "0001_initial"), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(
            name="Student",
            fields=[
                ("id", models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)),
                ("tenant", models.ForeignKey("tenancy.tenant", on_delete=models.PROTECT, related_name="student_registry_student_records")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("usn", models.CharField(max_length=40)),
                ("student_name", models.CharField(max_length=180)),
                ("student_email", models.EmailField(max_length=254, blank=True)),
                ("department", models.CharField(max_length=180, blank=True)),
                ("branch", models.CharField(max_length=180, blank=True)),
                ("semester", models.PositiveSmallIntegerField(null=True, blank=True)),
                ("academic_year", models.ForeignKey("academic.academicyear", on_delete=models.PROTECT, related_name="students")),
                ("programme", models.ForeignKey("academic.programme", on_delete=models.PROTECT, related_name="students")),
                ("course", models.ForeignKey("academic.course", on_delete=models.PROTECT, related_name="students", null=True, blank=True)),
                ("is_active", models.BooleanField(default=True)),
                ("version", models.PositiveIntegerField(default=1)),
            ],
            options={"constraints": [
                models.UniqueConstraint(fields=["tenant","usn"], name="student_tenant_usn"),
                models.CheckConstraint(condition=models.Q(usn__regex=r"^[A-Z0-9][A-Z0-9._/-]*$"), name="student_usn_canonical"),
            ]},
        ),
        migrations.CreateModel(
            name="StudentChange",
            fields=[
                ("id", models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)),
                ("tenant", models.ForeignKey("tenancy.tenant", on_delete=models.PROTECT, related_name="student_registry_studentchange_records")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("student", models.ForeignKey("student_registry.student", on_delete=models.PROTECT, related_name="changes")),
                ("actor", models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="attendance_student_changes")),
                ("reason", models.CharField(max_length=500)),
                ("before", models.JSONField()),
                ("after", models.JSONField()),
            ],
        ),
        migrations.CreateModel(
            name="Eligibility",
            fields=[
                ("id", models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)),
                ("tenant", models.ForeignKey("tenancy.tenant", on_delete=models.PROTECT, related_name="student_registry_eligibility_records")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("student", models.ForeignKey("student_registry.student", on_delete=models.PROTECT, related_name="eligibilities")),
                ("exam", models.ForeignKey("academic.examsession", on_delete=models.PROTECT, related_name="eligibilities")),
                ("subject", models.ForeignKey("academic.subject", on_delete=models.PROTECT, related_name="eligibilities")),
                ("status", models.CharField(max_length=32, choices=[("eligible", "Eligible"), ("ineligible", "Ineligible"), ("conditionally_eligible", "Conditionally eligible"), ("under_review", "Under review")])),
                ("reason", models.CharField(max_length=500, blank=True)),
                ("verified_by", models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="attendance_eligibilities")),
                ("verified_at", models.DateTimeField()),
                ("student_version", models.PositiveIntegerField()),
                ("version", models.PositiveIntegerField(default=1)),
            ],
            options={"constraints": [
                models.UniqueConstraint(fields=["tenant","student","exam","subject"], name="elig_student_exam_subject"),
            ]},
        ),
        migrations.CreateModel(
            name="ExamRegistration",
            fields=[
                ("id", models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)),
                ("tenant", models.ForeignKey("tenancy.tenant", on_delete=models.PROTECT, related_name="student_registry_examregistration_records")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("student", models.ForeignKey("student_registry.student", on_delete=models.PROTECT, related_name="registrations")),
                ("exam", models.ForeignKey("academic.examsession", on_delete=models.PROTECT, related_name="registrations")),
                ("subject", models.ForeignKey("academic.subject", on_delete=models.PROTECT, related_name="registrations")),
                ("eligibility", models.ForeignKey("student_registry.eligibility", on_delete=models.PROTECT, related_name="registrations")),
                ("status", models.CharField(max_length=24, choices=[("registered", "Registered"), ("withdrawn", "Withdrawn"), ("cancelled", "Cancelled"), ("pending", "Pending")], default="registered")),
                ("snapshot", models.JSONField(default=dict)),
                ("version", models.PositiveIntegerField(default=1)),
            ],
            options={"constraints": [
                models.UniqueConstraint(fields=["tenant","student","exam","subject"], name="reg_student_exam_subject"),
            ]},
        ),
        migrations.CreateModel(
            name="RegistrationChange",
            fields=[
                ("id", models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)),
                ("tenant", models.ForeignKey("tenancy.tenant", on_delete=models.PROTECT, related_name="student_registry_registrationchange_records")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("registration", models.ForeignKey("student_registry.examregistration", on_delete=models.PROTECT, related_name="changes")),
                ("actor", models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="attendance_registration_changes")),
                ("reason", models.CharField(max_length=500)),
                ("before", models.JSONField()),
                ("after", models.JSONField()),
            ],
        ),
        migrations.CreateModel(
            name="ImportBatch",
            fields=[
                ("id", models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)),
                ("tenant", models.ForeignKey("tenancy.tenant", on_delete=models.PROTECT, related_name="student_registry_importbatch_records")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("actor", models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="attendance_imports")),
                ("exam", models.ForeignKey("academic.examsession", on_delete=models.PROTECT, related_name="registration_imports")),
                ("rows", models.JSONField(default=list)),
                ("status", models.CharField(max_length=16, default="preview")),
                ("expires_at", models.DateTimeField()),
                ("committed_at", models.DateTimeField(null=True, blank=True)),
                ("result", models.JSONField(default=dict)),
            ],
        ),
    ]