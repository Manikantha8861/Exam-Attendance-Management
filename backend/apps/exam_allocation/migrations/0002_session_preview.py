import uuid
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("exam_allocation", "0001_initial"), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name="AllocationPreview", fields=[
            ("id", models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)),
            ("tenant", models.ForeignKey("tenancy.Tenant", on_delete=models.PROTECT)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("updated_at", models.DateTimeField(auto_now=True)),
            ("actor", models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)),
            ("dataset_digest", models.CharField(max_length=64)),
            ("expires_at", models.DateTimeField()),
            ("revoked_at", models.DateTimeField(null=True, blank=True)),
            ("consumed_key", models.UUIDField(null=True, blank=True)),
        ]),
        migrations.CreateModel(name="RoomSession", fields=[
            ("id", models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)),
            ("tenant", models.ForeignKey("tenancy.Tenant", on_delete=models.PROTECT)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
            ("updated_at", models.DateTimeField(auto_now=True)),
            ("exam_room", models.ForeignKey("exam_allocation.examroom", on_delete=models.PROTECT, related_name="sessions")),
            ("assignment", models.ForeignKey("exam_allocation.assignment", on_delete=models.PROTECT, related_name="sessions")),
            ("status", models.CharField(max_length=12, default="open")),
            ("opened_by", models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="opened_room_sessions")),
            ("opened_at", models.DateTimeField()),
            ("closed_by", models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
                                            related_name="closed_room_sessions")),
            ("closed_at", models.DateTimeField(null=True, blank=True)),
            ("closure_snapshot", models.JSONField(null=True, blank=True)),
            ("version", models.PositiveIntegerField(default=1)),
        ], options={"constraints": [models.UniqueConstraint(fields=["exam_room"], condition=models.Q(status="open"),
                                                             name="stage5_one_open_room_session")]}),
    ]