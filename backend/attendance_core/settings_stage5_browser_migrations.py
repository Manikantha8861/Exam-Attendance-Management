"""Isolated one-shot Stage 5 migration settings."""
import sys
from django.core.exceptions import ImproperlyConfigured
from .settings import *  # noqa: F403

# Accidental-use check. The container and database enforce their own boundary.
if sys.argv[1:] != ["migrate"] or APP_ENV != "test":
    raise ImproperlyConfigured("Stage 5 migration runner required")

db = DATABASES["default"]
if (
    set(DATABASES) != {"default"}
    or db["ENGINE"] != "django.db.backends.postgresql"
    or (db["HOST"], db["PORT"], db["NAME"], db["USER"])
    != ("127.0.0.1", "5432", "stage5_browser_disposable", "stage5_browser_migrator")
    or db.get("OPTIONS")
):
    raise ImproperlyConfigured("Unexpected Stage 5 migration target")

db["OPTIONS"] = {
    "hostaddr": "127.0.0.1",
    "connect_timeout": 5,
    "require_auth": "scram-sha-256",
    "options": "-c lock_timeout=5000 -c statement_timeout=60000",
}
# Exclude the frozen application from this migration operation.
INSTALLED_APPS = [app for app in INSTALLED_APPS if app != "apps.physical_qr"]
ROOT_URLCONF = None
WSGI_APPLICATION = None
ASGI_APPLICATION = None
