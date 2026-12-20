"""Independent settings. No implicit database or secret fallback."""
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def required(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise ImproperlyConfigured(f"{name} must be configured explicitly")
    return value


def csv_setting(name):
    return [item.strip() for item in os.environ.get(name, "").split(",") if item.strip()]


APP_ENV = required("ATTENDANCE_ENV")
if APP_ENV not in {"development", "test", "staging", "production"}:
    raise ImproperlyConfigured("Invalid ATTENDANCE_ENV")

SECRET_KEY = required("DJANGO_SECRET_KEY")
DEBUG = False
ALLOWED_HOSTS = csv_setting("DJANGO_ALLOWED_HOSTS")
if not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS:
    raise ImproperlyConfigured("Explicit DJANGO_ALLOWED_HOSTS are required")
CSRF_TRUSTED_ORIGINS = csv_setting("DJANGO_CSRF_TRUSTED_ORIGINS")

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "apps.tenancy",
    "apps.identity",
    "apps.academic",
    "apps.student_registry",
    "apps.exam_allocation",
    "apps.physical_qr",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "attendance_core.urls"
WSGI_APPLICATION = "attendance_core.wsgi.application"
ASGI_APPLICATION = "attendance_core.asgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": required("POSTGRES_DB"),
        "USER": required("POSTGRES_USER"),
        "PASSWORD": required("POSTGRES_PASSWORD"),
        "HOST": required("POSTGRES_HOST"),
        "PORT": required("POSTGRES_PORT"),
        "CONN_MAX_AGE": 0,
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Secure defaults. Plain HTTP is limited to explicitly requested local development.
local_http = os.environ.get("ATTENDANCE_INSECURE_LOCAL_HTTP", "0") == "1"
if local_http and (APP_ENV != "development" or any(
    host not in {"localhost", "127.0.0.1", "[::1]"} for host in ALLOWED_HOSTS
)):
    raise ImproperlyConfigured("Insecure cookies are permitted only for local development")
SESSION_COOKIE_SECURE = not local_http
CSRF_COOKIE_SECURE = not local_http
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SESSION_ENGINE = "django.contrib.sessions.backends.db"
SESSION_COOKIE_NAME = "admiezo_attendance_session"
CSRF_COOKIE_NAME = "admiezo_attendance_csrf"
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
USE_TZ = True
TIME_ZONE = "UTC"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# No emergency issuer roles or scope resolver are enabled by default.
ATTENDANCE_EMERGENCY_APPROVER_ROLES = csv_setting("ATTENDANCE_EMERGENCY_APPROVER_ROLES")
ATTENDANCE_SCOPE_VALIDATOR = os.environ.get("ATTENDANCE_SCOPE_VALIDATOR", "")
ATTENDANCE_WEBAUTHN_RP_ID = os.environ.get("ATTENDANCE_WEBAUTHN_RP_ID", "")
ATTENDANCE_WEBAUTHN_ORIGIN = os.environ.get("ATTENDANCE_WEBAUTHN_ORIGIN", "")
ATTENDANCE_TOTP_ENCRYPTION_KEY = os.environ.get("ATTENDANCE_TOTP_ENCRYPTION_KEY", "")
