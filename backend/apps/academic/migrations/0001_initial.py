import uuid

from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = [("tenancy", "0001_initial")]
    operations = [
        migrations.CreateModel(
            name="AcademicYear",
            fields=[
                ("id", models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)),
                ("tenant", models.ForeignKey("tenancy.tenant", on_delete=models.PROTECT, related_name="academic_academicyear_records")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("label", models.CharField(max_length=32)),
                ("starts_on", models.DateField()),
                ("ends_on", models.DateField()),
                ("is_active", models.BooleanField(default=True)),
                ("version", models.PositiveIntegerField(default=1)),
            ],
            options={"constraints": [
                models.UniqueConstraint(fields=["tenant","label"], name="acad_year_tenant_label"),
            ]},
        ),
        migrations.CreateModel(
            name="Regulation",
            fields=[
                ("id", models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)),
                ("tenant", models.ForeignKey("tenancy.tenant", on_delete=models.PROTECT, related_name="academic_regulation_records")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("code", models.CharField(max_length=32)),
                ("name", models.CharField(max_length=180)),
                ("effective_from", models.DateField()),
                ("effective_to", models.DateField(null=True, blank=True)),
                ("is_active", models.BooleanField(default=True)),
                ("version", models.PositiveIntegerField(default=1)),
            ],
            options={"constraints": [
                models.UniqueConstraint(fields=["tenant","code"], name="acad_reg_tenant_code"),
            ]},
        ),
        migrations.CreateModel(
            name="AcademicYearRegulation",
            fields=[
                ("id", models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)),
                ("tenant", models.ForeignKey("tenancy.tenant", on_delete=models.PROTECT, related_name="academic_academicyearregulation_records")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("academic_year", models.ForeignKey("academic.academicyear", on_delete=models.PROTECT, related_name="regulation_mappings")),
                ("regulation", models.ForeignKey("academic.regulation", on_delete=models.PROTECT, related_name="year_mappings")),
                ("is_active", models.BooleanField(default=True)),
                ("version", models.PositiveIntegerField(default=1)),
            ],
            options={"constraints": [
                models.UniqueConstraint(fields=["tenant","academic_year","regulation"], name="acad_year_reg_unique"),
            ]},
        ),
        migrations.CreateModel(
            name="Term",
            fields=[
                ("id", models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)),
                ("tenant", models.ForeignKey("tenancy.tenant", on_delete=models.PROTECT, related_name="academic_term_records")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("academic_year", models.ForeignKey("academic.academicyear", on_delete=models.PROTECT, related_name="terms")),
                ("name", models.CharField(max_length=80)),
                ("sequence", models.DecimalField(max_digits=5, decimal_places=1)),
                ("starts_on", models.DateField()),
                ("ends_on", models.DateField()),
                ("is_active", models.BooleanField(default=True)),
                ("version", models.PositiveIntegerField(default=1)),
            ],
            options={"constraints": [
                models.UniqueConstraint(fields=["academic_year","sequence"], name="acad_term_year_sequence"),
            ]},
        ),
        migrations.CreateModel(
            name="Programme",
            fields=[
                ("id", models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)),
                ("tenant", models.ForeignKey("tenancy.tenant", on_delete=models.PROTECT, related_name="academic_programme_records")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("code", models.CharField(max_length=32)),
                ("name", models.CharField(max_length=180)),
                ("regulation", models.ForeignKey("academic.regulation", on_delete=models.PROTECT, related_name="programmes")),
                ("is_active", models.BooleanField(default=True)),
                ("version", models.PositiveIntegerField(default=1)),
            ],
            options={"constraints": [
                models.UniqueConstraint(fields=["tenant","code"], name="acad_prog_tenant_code"),
            ]},
        ),
        migrations.CreateModel(
            name="Course",
            fields=[
                ("id", models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)),
                ("tenant", models.ForeignKey("tenancy.tenant", on_delete=models.PROTECT, related_name="academic_course_records")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("programme", models.ForeignKey("academic.programme", on_delete=models.PROTECT, related_name="courses")),
                ("regulation", models.ForeignKey("academic.regulation", on_delete=models.PROTECT, related_name="courses")),
                ("code", models.CharField(max_length=32)),
                ("name", models.CharField(max_length=180)),
                ("duration_terms", models.PositiveSmallIntegerField()),
                ("is_active", models.BooleanField(default=True)),
                ("version", models.PositiveIntegerField(default=1)),
            ],
            options={"constraints": [
                models.UniqueConstraint(fields=["tenant","code"], name="acad_course_tenant_code"),
            ]},
        ),
        migrations.CreateModel(
            name="Subject",
            fields=[
                ("id", models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)),
                ("tenant", models.ForeignKey("tenancy.tenant", on_delete=models.PROTECT, related_name="academic_subject_records")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("programme", models.ForeignKey("academic.programme", on_delete=models.PROTECT, related_name="subjects")),
                ("course", models.ForeignKey("academic.course", on_delete=models.PROTECT, related_name="subjects", null=True, blank=True)),
                ("source_academic_year", models.ForeignKey("academic.academicyear", on_delete=models.PROTECT, related_name="source_subjects", null=True, blank=True)),
                ("source_term", models.ForeignKey("academic.term", on_delete=models.PROTECT, related_name="source_subjects", null=True, blank=True)),
                ("code", models.CharField(max_length=32)),
                ("name", models.CharField(max_length=180)),
                ("semester", models.PositiveSmallIntegerField()),
                ("availability_type", models.CharField(max_length=24, choices=[("regular", "Regular"), ("backlog", "Backlog"), ("supplementary", "Supplementary"), ("carry_forward", "Carry forward"), ("equivalent", "Equivalent")], default="regular")),
                ("is_active", models.BooleanField(default=True)),
                ("version", models.PositiveIntegerField(default=1)),
            ],
            options={"constraints": [
                models.UniqueConstraint(fields=["tenant","programme","course","code"], name="acad_subj_course_code", condition=models.Q(course__isnull=False)),
                models.UniqueConstraint(fields=["tenant","programme","code"], name="acad_subj_no_course_code", condition=models.Q(course__isnull=True)),
                models.CheckConstraint(condition=models.Q(code__regex=r"^[A-Z0-9][A-Z0-9._/-]*$"), name="acad_subj_code_canonical"),
            ]},
        ),
        migrations.CreateModel(
            name="ExamSession",
            fields=[
                ("id", models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)),
                ("tenant", models.ForeignKey("tenancy.tenant", on_delete=models.PROTECT, related_name="academic_examsession_records")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("academic_year", models.ForeignKey("academic.academicyear", on_delete=models.PROTECT, related_name="exam_sessions")),
                ("programme", models.ForeignKey("academic.programme", on_delete=models.PROTECT, related_name="exam_sessions")),
                ("term", models.ForeignKey("academic.term", on_delete=models.PROTECT, related_name="exam_sessions")),
                ("name", models.CharField(max_length=120)),
                ("starts_at", models.DateTimeField()),
                ("ends_at", models.DateTimeField()),
                ("is_active", models.BooleanField(default=True)),
                ("version", models.PositiveIntegerField(default=1)),
            ],
            options={"constraints": [
                models.UniqueConstraint(fields=["tenant","academic_year","programme","name"], name="acad_exam_scope_name"),
            ]},
        ),
    ]