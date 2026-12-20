"""Isolated Stage 5 browser settings; never use for production."""
from django.core.exceptions import ImproperlyConfigured
from django.http import HttpResponseForbidden
from .settings import *  # noqa: F403

if APP_ENV != "test":  # noqa: F405
    raise ImproperlyConfigured("Stage 5 browser settings require ATTENDANCE_ENV=test")
if os.environ.get("ATTENDANCE_INSECURE_LOCAL_HTTP", "0") != "0":  # noqa: F405
    raise ImproperlyConfigured("Secure cookies are required")
if (not SESSION_COOKIE_SECURE or not CSRF_COOKIE_SECURE  # noqa: F405
        or "django.middleware.csrf.CsrfViewMiddleware" not in MIDDLEWARE  # noqa: F405
        or "django.contrib.auth.middleware.AuthenticationMiddleware" not in MIDDLEWARE):  # noqa: F405
    raise ImproperlyConfigured("Authentication, CSRF and secure cookies are required")
if (set(DATABASES) != {"default"} or DATABASES["default"]["ENGINE"] != "django.db.backends.postgresql"  # noqa: F405
        or DATABASES["default"]["HOST"] != "postgres"  # noqa: F405
        or str(DATABASES["default"]["PORT"]) != "5432"  # noqa: F405
        or DATABASES["default"]["NAME"] != "stage5_browser_disposable"  # noqa: F405
        or DATABASES["default"]["USER"] != "stage5_browser_user"  # noqa: F405
        or DATABASES["default"].get("OPTIONS")):  # noqa: F405
    raise ImproperlyConfigured("Unexpected Stage 5 database configuration")
if ALLOWED_HOSTS != ["localhost"] or CSRF_TRUSTED_ORIGINS != ["https://localhost:8443"]:  # noqa: F405
    raise ImproperlyConfigured("Exact localhost host and HTTPS origin are required")

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
USE_X_FORWARDED_HOST = False
USE_X_FORWARDED_PORT = False


class Stage5ProxyGuard:
    """Require Caddy's fixed peer before trusting forwarded scheme information.

    Gunicorn must independently require a client certificate. Docker host
    administrators and holders of the Caddy client key remain trusted.
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if (request.META.get("REMOTE_ADDR") != "172.29.241.2"
                or request.META.get("HTTP_X_FORWARDED_PROTO") != "https"):
            return HttpResponseForbidden("Proxy access required")
        return self.get_response(request)


MIDDLEWARE = ["attendance_core.settings_stage5_browser.Stage5ProxyGuard", *MIDDLEWARE]  # noqa: F405
