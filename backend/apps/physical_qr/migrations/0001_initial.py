import uuid
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = [("tenancy", "0001_initial"), ("exam_allocation", "0002_session_preview"),
                    migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name="PhysicalQR", fields=[
            ("id", models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)),
            ("tenant", models.ForeignKey("tenancy.Tenant", on_delete=models.PROTECT)),
            ("raw_payload", models.TextField()), ("physical_id", models.CharField(max_length=240)),
            ("canonical_id", models.CharField(max_length=240)),
            ("session", models.ForeignKey("exam_allocation.RoomSession", on_delete=models.PROTECT, related_name="physical_scans")),
            ("allocation", models.ForeignKey("exam_allocation.Allocation", null=True, blank=True,
                                               on_delete=models.PROTECT, related_name="physical_scans")),
            ("scanned_by", models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="qr_scans")),
            ("scanned_at", models.DateTimeField(auto_now_add=True)),
            ("associated_at", models.DateTimeField(null=True, blank=True)),
            ("version", models.PositiveIntegerField(default=1)),
        ], options={"constraints": [
            models.UniqueConstraint(fields=["tenant", "canonical_id"], name="qr_tenant_canonical_unique"),
            models.UniqueConstraint(fields=["allocation"], condition=models.Q(allocation__isnull=False),
                                    name="qr_allocation_unique"),
        ]}),
        migrations.CreateModel(name="QRHistory", fields=[
            ("id", models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)),
            ("tenant", models.ForeignKey("tenancy.Tenant", on_delete=models.PROTECT)),
            ("qr", models.ForeignKey("physical_qr.PhysicalQR", on_delete=models.PROTECT, related_name="history")),
            ("actor", models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)),
            ("action", models.CharField(max_length=32)), ("reason", models.CharField(max_length=500, blank=True)),
            ("before", models.JSONField(default=dict)), ("after", models.JSONField(default=dict)),
            ("created_at", models.DateTimeField(auto_now_add=True)),
        ]),
    ]