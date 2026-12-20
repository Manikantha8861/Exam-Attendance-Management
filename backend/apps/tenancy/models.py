import uuid

from django.conf import settings
from django.db import models


class Tenant(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=180)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class Membership(models.Model):
    class Role(models.TextChoices):
        EXAM_ADMIN = "exam_admin", "Examination administrator"
        EXAM_SUPERVISOR = "exam_supervisor", "Examination supervisor"
        INVIGILATOR = "invigilator", "Invigilator"
        CORRECTION_OFFICER = "correction_officer", "Correction officer"
        REPORTING = "reporting", "Reporting"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.ForeignKey(Tenant, on_delete=models.PROTECT, related_name="memberships")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                             related_name="attendance_memberships")
    role = models.CharField(max_length=32, choices=Role.choices)
    # Grants are checked against an operation allowlist by server-side services.
    permissions = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant", "user"], name="attendance_unique_membership"),
        ]
