import uuid

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True
    dependencies = [("tenancy", "0001_initial"), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(
            name="AccessSession",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="attendance_sessions", to=settings.AUTH_USER_MODEL)),
                ("tenant", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="access_sessions", to="tenancy.tenant")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("expires_at", models.DateTimeField(db_index=True)),
                ("revoked_at", models.DateTimeField(blank=True, null=True)),
                ("revoked_reason", models.CharField(blank=True, max_length=80)),
                ("step_up_at", models.DateTimeField(blank=True, null=True)),
                ("step_up_method", models.CharField(blank=True, max_length=24)),
            ],
        ),
        migrations.CreateModel(
            name="Authenticator",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="attendance_authenticators", to=settings.AUTH_USER_MODEL)),
                ("kind", models.CharField(choices=[("webauthn", "WebAuthn"), ("totp", "Authenticator app")], max_length=16)),
                ("credential_id", models.BinaryField(blank=True, null=True, unique=True)),
                ("public_key", models.BinaryField(blank=True, null=True)),
                ("sign_count", models.PositiveBigIntegerField(default=0)),
                ("encrypted_totp_secret", models.TextField(blank=True)),
                ("last_totp_counter", models.BigIntegerField(default=-1)),
                ("verified_at", models.DateTimeField(blank=True, null=True)),
                ("revoked_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
        ),
        migrations.CreateModel(
            name="WebAuthnChallenge",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("session", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="webauthn_challenges", to="identity.accesssession")),
                ("challenge", models.BinaryField()),
                ("expires_at", models.DateTimeField()),
                ("consumed_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
        ),
        migrations.CreateModel(
            name="AttemptWindow",
            fields=[
                ("key", models.CharField(max_length=64, primary_key=True, serialize=False)),
                ("starts_at", models.DateTimeField()),
                ("attempts", models.PositiveIntegerField(default=0)),
            ],
        ),
        migrations.CreateModel(
            name="EmergencyGrant",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("tenant", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="emergency_grants", to="tenancy.tenant")),
                ("recipient_session", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="emergency_grants", to="identity.accesssession")),
                ("issued_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="issued_attendance_grants", to=settings.AUTH_USER_MODEL)),
                ("permission", models.CharField(max_length=100)),
                ("exam_id", models.UUIDField()),
                ("room_id", models.UUIDField()),
                ("reason", models.CharField(max_length=500)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("expires_at", models.DateTimeField(db_index=True)),
                ("revoked_at", models.DateTimeField(blank=True, null=True)),
                ("revoked_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="revoked_attendance_grants", to=settings.AUTH_USER_MODEL, blank=True, null=True)),
            ],
            options={"indexes": [models.Index(fields=["tenant", "recipient_session", "permission"], name="att_grant_scope_idx")]},
        ),
        migrations.CreateModel(
            name="AuditEvent",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("tenant", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="audit_events", to="tenancy.tenant", blank=True, null=True)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="attendance_audit_events", to=settings.AUTH_USER_MODEL, blank=True, null=True)),
                ("grant", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="audit_events", to="identity.emergencygrant", blank=True, null=True)),
                ("action", models.CharField(max_length=100)),
                ("target_type", models.CharField(blank=True, max_length=80)),
                ("target_id", models.CharField(blank=True, max_length=100)),
                ("outcome", models.CharField(max_length=16)),
                ("reason", models.CharField(blank=True, max_length=500)),
                ("context", models.JSONField(default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
            ],
        ),
    ]
