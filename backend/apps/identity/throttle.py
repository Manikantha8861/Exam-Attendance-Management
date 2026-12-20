import hashlib
import hmac
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from ninja.errors import HttpError

from .models import AttemptWindow


def _key(value):
    return hmac.new(settings.SECRET_KEY.encode(), value.encode(), hashlib.sha256).hexdigest()


def check_attempt(request, *, purpose, identifier):
    """Count attempts before verification. Do not trust forwarded IP headers."""
    now = timezone.now()
    ip = request.META.get("REMOTE_ADDR", "unknown")
    limits = [(_key(purpose + ":ip:" + ip), 30),
              (_key(purpose + ":account:" + identifier.casefold()), 5)]
    blocked = False
    with transaction.atomic():
        for key, limit in limits:
            window, _ = AttemptWindow.objects.select_for_update().get_or_create(
                key=key, defaults={"starts_at": now},
            )
            if now - window.starts_at >= timedelta(minutes=15):
                window.starts_at = now
                window.attempts = 0
            window.attempts += 1
            window.save(update_fields=["starts_at", "attempts"])
            blocked = blocked or window.attempts > limit
    if blocked:
        raise HttpError(429, "Too many authentication attempts")
