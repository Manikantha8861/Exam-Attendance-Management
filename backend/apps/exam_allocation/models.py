import uuid
from django.conf import settings
from django.db import models


class TenantRecord(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.ForeignKey("tenancy.Tenant", on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Invigilator(TenantRecord):
    membership = models.OneToOneField("tenancy.Membership", on_delete=models.PROTECT, related_name="invigilator_profile")
    eligible = models.BooleanField(default=True)
    active = models.BooleanField(default=True)
    version = models.PositiveIntegerField(default=1)


class Room(TenantRecord):
    code = models.CharField(max_length=60)
    name = models.CharField(max_length=180)
    capacity = models.PositiveIntegerField()
    active = models.BooleanField(default=True)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant", "code"], name="stage5_room_code"),
            models.CheckConstraint(condition=models.Q(capacity__gt=0), name="stage5_room_capacity_positive"),
        ]


class ExamRoom(TenantRecord):
    exam = models.ForeignKey("academic.ExamSession", on_delete=models.PROTECT)
    room = models.ForeignKey(Room, on_delete=models.PROTECT)
    capacity = models.PositiveIntegerField()
    active = models.BooleanField(default=True)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant", "exam", "room"], name="stage5_exam_room"),
            models.CheckConstraint(condition=models.Q(capacity__gt=0), name="stage5_exam_room_capacity"),
        ]


class Assignment(TenantRecord):
    exam_room = models.ForeignKey(ExamRoom, on_delete=models.PROTECT, related_name="assignments")
    invigilator = models.ForeignKey(Invigilator, on_delete=models.PROTECT, related_name="assignments")
    active = models.BooleanField(default=True)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["exam_room"], condition=models.Q(active=True), name="stage5_one_room_invigilator"),
            models.UniqueConstraint(fields=["exam_room", "invigilator"], condition=models.Q(active=True), name="stage5_assignment_unique"),
        ]


class Allocation(TenantRecord):
    registration = models.ForeignKey("student_registry.ExamRegistration", on_delete=models.PROTECT)
    exam_room = models.ForeignKey(ExamRoom, on_delete=models.PROTECT, related_name="allocations")
    seat = models.PositiveIntegerField()
    active = models.BooleanField(default=True)
    snapshot = models.JSONField(default=dict)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["registration"], condition=models.Q(active=True), name="stage5_one_active_allocation"),
            models.UniqueConstraint(fields=["exam_room", "seat"], condition=models.Q(active=True), name="stage5_room_seat_unique"),
            models.CheckConstraint(condition=models.Q(seat__gt=0), name="stage5_seat_positive"),
        ]


class Change(TenantRecord):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    kind = models.CharField(max_length=40)
    object_id = models.UUIDField()
    reason = models.CharField(max_length=500)
    before = models.JSONField(default=dict)
    after = models.JSONField(default=dict)

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("History cannot be updated")
        kwargs["force_insert"] = True
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("History cannot be deleted")


class Confirmation(TenantRecord):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    key = models.UUIDField()
    digest = models.CharField(max_length=64)
    result = models.JSONField(default=dict)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["tenant", "key"], name="stage5_confirm_key")]

class AllocationPreview(TenantRecord):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    dataset_digest = models.CharField(max_length=64)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    consumed_key = models.UUIDField(null=True, blank=True)


class RoomSession(TenantRecord):
    exam_room = models.ForeignKey(ExamRoom, on_delete=models.PROTECT, related_name="sessions")
    assignment = models.ForeignKey(Assignment, on_delete=models.PROTECT, related_name="sessions")
    status = models.CharField(max_length=12, default="open")
    opened_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="opened_room_sessions")
    opened_at = models.DateTimeField()
    closed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
                                  related_name="closed_room_sessions")
    closed_at = models.DateTimeField(null=True, blank=True)
    closure_snapshot = models.JSONField(null=True, blank=True)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["exam_room"], condition=models.Q(status="open"),
                                               name="stage5_one_open_room_session")]