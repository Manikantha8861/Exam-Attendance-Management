"""Source-level checks for the isolated Stage 5 browser settings."""
from types import SimpleNamespace
from unittest import skipUnless

from django.conf import settings
from django.test import SimpleTestCase



@skipUnless(settings.SETTINGS_MODULE == "attendance_core.settings_stage5_browser",
            "Run only with the isolated Stage 5 browser settings.")
class Stage5BrowserSettingsTests(SimpleTestCase):
    def test_security_configuration(self):
        self.assertEqual(settings.APP_ENV, "test")
        self.assertEqual(settings.ALLOWED_HOSTS, ["localhost"])
        self.assertEqual(settings.CSRF_TRUSTED_ORIGINS, ["https://localhost:8443"])
        self.assertTrue(settings.SESSION_COOKIE_SECURE)
        self.assertTrue(settings.CSRF_COOKIE_SECURE)
        self.assertIn("django.middleware.csrf.CsrfViewMiddleware", settings.MIDDLEWARE)
        self.assertIn("django.contrib.auth.middleware.AuthenticationMiddleware", settings.MIDDLEWARE)
        self.assertEqual(settings.SECURE_PROXY_SSL_HEADER, ("HTTP_X_FORWARDED_PROTO", "https"))

    def test_database_target(self):
        self.assertEqual(set(settings.DATABASES), {"default"})
        db = settings.DATABASES["default"]
        self.assertEqual((db["HOST"], str(db["PORT"]), db["NAME"], db["USER"]),
                         ("postgres", "5432", "stage5_browser_disposable", "stage5_browser_user"))

    def test_only_caddy_source_and_exact_scheme_reach_application(self):
        from attendance_core.settings_stage5_browser import Stage5ProxyGuard
        marker = object()
        guard = Stage5ProxyGuard(lambda request: marker)
        for meta in ({}, {"REMOTE_ADDR": "172.29.241.3", "HTTP_X_FORWARDED_PROTO": "https"},
                     {"REMOTE_ADDR": "172.29.241.2", "HTTP_X_FORWARDED_PROTO": "http"}):
            self.assertEqual(guard(SimpleNamespace(META=meta)).status_code, 403)
        self.assertIs(guard(SimpleNamespace(META={
            "REMOTE_ADDR": "172.29.241.2", "HTTP_X_FORWARDED_PROTO": "https",
        })), marker)

