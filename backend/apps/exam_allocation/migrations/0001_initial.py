import uuid
from django.conf import settings
from django.db import migrations, models

class Migration(migrations.Migration):
    initial = True
    dependencies = [("tenancy", "0001_initial"), ("academic", "0001_initial"), ("student_registry", "0001_initial"), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name="Invigilator", fields=[
            ("id", models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)),
            ("tenant", models.ForeignKey("tenancy.Tenant", on_delete=models.PROTECT)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("updated_at", models.DateTimeField(auto_now=True)),
            ("membership", models.OneToOneField("tenancy.Membership", on_delete=models.PROTECT, related_name="invigilator_profile")),
            ("eligible", models.BooleanField(default=True)),
            ("active", models.BooleanField(default=True)),
            ("version", models.PositiveIntegerField(default=1)),
        ], options={"constraints": [
        ]}),
        migrations.CreateModel(name="Room", fields=[
            ("id", models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)),
            ("tenant", models.ForeignKey("tenancy.Tenant", on_delete=models.PROTECT)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("updated_at", models.DateTimeField(auto_now=True)),
            ("code", models.CharField(max_length=60)),
            ("name", models.CharField(max_length=180)),
            ("capacity", models.PositiveIntegerField()),
            ("active", models.BooleanField(default=True)),
            ("version", models.PositiveIntegerField(default=1)),
        ], options={"constraints": [
            models.UniqueConstraint(fields=["tenant", "code"], name="stage5_room_code"),
            models.CheckConstraint(condition=models.Q(capacity__gt=0), name="stage5_room_capacity_positive"),
        ]}),
        migrations.CreateModel(name="ExamRoom", fields=[
            ("id", models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)),
            ("tenant", models.ForeignKey("tenancy.Tenant", on_delete=models.PROTECT)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("updated_at", models.DateTimeField(auto_now=True)),
            ("exam", models.ForeignKey("academic.ExamSession", on_delete=models.PROTECT)),
            ("room", models.ForeignKey("exam_allocation.room", on_delete=models.PROTECT)),
            ("capacity", models.PositiveIntegerField()),
            ("active", models.BooleanField(default=True)),
            ("version", models.PositiveIntegerField(default=1)),
        ], options={"constraints": [
            models.UniqueConstraint(fields=["tenant", "exam", "room"], name="stage5_exam_room"),
            models.CheckConstraint(condition=models.Q(capacity__gt=0), name="stage5_exam_room_capacity"),
        ]}),
        migrations.CreateModel(name="Assignment", fields=[
            ("id", models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)),
            ("tenant", models.ForeignKey("tenancy.Tenant", on_delete=models.PROTECT)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("updated_at", models.DateTimeField(auto_now=True)),
            ("exam_room", models.ForeignKey("exam_allocation.examroom", on_delete=models.PROTECT, related_name="assignments")),
            ("invigilator", models.ForeignKey("exam_allocation.invigilator", on_delete=models.PROTECT, related_name="assignments")),
            ("active", models.BooleanField(default=True)),
            ("version", models.PositiveIntegerField(default=1)),
        ], options={"constraints": [
            models.UniqueConstraint(fields=["exam_room"], condition=models.Q(active=True), name="stage5_one_room_invigilator"),
            models.UniqueConstraint(fields=["exam_room", "invigilator"], condition=models.Q(active=True), name="stage5_assignment_unique"),
        ]}),
        migrations.CreateModel(name="Allocation", fields=[
            ("id", models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)),
            ("tenant", models.ForeignKey("tenancy.Tenant", on_delete=models.PROTECT)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("updated_at", models.DateTimeField(auto_now=True)),
            ("registration", models.ForeignKey("student_registry.ExamRegistration", on_delete=models.PROTECT)),
            ("exam_room", models.ForeignKey("exam_allocation.examroom", on_delete=models.PROTECT, related_name="allocations")),
            ("seat", models.PositiveIntegerField()),
            ("active", models.BooleanField(default=True)),
            ("snapshot", models.JSONField(default=dict)),
            ("version", models.PositiveIntegerField(default=1)),
        ], options={"constraints": [
            models.UniqueConstraint(fields=["registration"], condition=models.Q(active=True), name="stage5_one_active_allocation"),
            models.UniqueConstraint(fields=["exam_room", "seat"], condition=models.Q(active=True), name="stage5_room_seat_unique"),
            models.CheckConstraint(condition=models.Q(seat__gt=0), name="stage5_seat_positive"),
        ]}),
        migrations.CreateModel(name="Change", fields=[
            ("id", models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)),
            ("tenant", models.ForeignKey("tenancy.Tenant", on_delete=models.PROTECT)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("updated_at", models.DateTimeField(auto_now=True)),
            ("actor", models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)),
            ("kind", models.CharField(max_length=40)),
            ("object_id", models.UUIDField()),
            ("reason", models.CharField(max_length=500)),
            ("before", models.JSONField(default=dict)),
            ("after", models.JSONField(default=dict)),
        ], options={"constraints": [
        ]}),
        migrations.CreateModel(name="Confirmation", fields=[
            ("id", models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)),
            ("tenant", models.ForeignKey("tenancy.Tenant", on_delete=models.PROTECT)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("updated_at", models.DateTimeField(auto_now=True)),
            ("actor", models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)),
            ("key", models.UUIDField()),
            ("digest", models.CharField(max_length=64)),
            ("result", models.JSONField(default=dict)),
        ], options={"constraints": [
        ]}),
    ]