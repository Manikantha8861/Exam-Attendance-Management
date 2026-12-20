import uuid

from django.conf import settings
from django.db import models


class AccessSession(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="attendance_sessions")
    tenant = models.ForeignKey("tenancy.Tenant", on_delete=models.PROTECT, related_name="access_sessions")
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(db_index=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_reason = models.CharField(max_length=80, blank=True)
    step_up_at = models.DateTimeField(null=True, blank=True)
    step_up_method = models.CharField(max_length=24, blank=True)


class Authenticator(models.Model):
    class Kind(models.TextChoices):
        WEBAUTHN = "webauthn", "WebAuthn"
        TOTP = "totp", "Authenticator app"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="attendance_authenticators")
    kind = models.CharField(max_length=16, choices=Kind.choices)
    credential_id = models.BinaryField(unique=True, null=True, blank=True)
    public_key = models.BinaryField(null=True, blank=True)
    sign_count = models.PositiveBigIntegerField(default=0)
    encrypted_totp_secret = models.TextField(blank=True)
    last_totp_counter = models.BigIntegerField(default=-1)
    verified_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class WebAuthnChallenge(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    session = models.ForeignKey(AccessSession, on_delete=models.PROTECT, related_name="webauthn_challenges")
    challenge = models.BinaryField()
    expires_at = models.DateTimeField()
    consumed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class AttemptWindow(models.Model):
    key = models.CharField(max_length=64, primary_key=True)
    starts_at = models.DateTimeField()
    attempts = models.PositiveIntegerField(default=0)


class EmergencyGrant(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.ForeignKey("tenancy.Tenant", on_delete=models.PROTECT, related_name="emergency_grants")
    recipient_session = models.ForeignKey(AccessSession, on_delete=models.PROTECT, related_name="emergency_grants")
    issued_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="issued_attendance_grants")
    permission = models.CharField(max_length=100)
    exam_id = models.UUIDField()
    room_id = models.UUIDField()
    reason = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(db_index=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="revoked_attendance_grants")

    class Meta:
        indexes = [models.Index(fields=["tenant", "recipient_session", "permission"], name="att_grant_scope_idx")]


class AuditEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.ForeignKey("tenancy.Tenant", null=True, blank=True, on_delete=models.PROTECT, related_name="audit_events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="attendance_audit_events")
    grant = models.ForeignKey(EmergencyGrant, null=True, blank=True, on_delete=models.PROTECT, related_name="audit_events")
    action = models.CharField(max_length=100)
    target_type = models.CharField(max_length=80, blank=True)
    target_id = models.CharField(max_length=100, blank=True)
    outcome = models.CharField(max_length=16)
    reason = models.CharField(max_length=500, blank=True)
    context = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("Audit events cannot be updated")
        kwargs["force_insert"] = True
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Audit events cannot be deleted")
