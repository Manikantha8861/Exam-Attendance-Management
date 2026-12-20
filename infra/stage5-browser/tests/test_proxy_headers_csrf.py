"""Runtime specification: execute only in an authorized isolated browser environment."""
import unittest


@unittest.skip("BLOCKED: isolated HTTP probe harness and synthetic login not yet implemented")
class ProxyAndCSRFSpecification(unittest.TestCase):
    def test_forged_forwarding_headers_are_sanitized(self):
        """Forged Forwarded and X-Forwarded-* values cannot change Django's host or scheme."""

    def test_secure_session_and_csrf_cookies(self):
        """Session and CSRF cookies carry Secure; session cookie also carries HttpOnly."""

    def test_valid_csrf_and_invalid_csrf_requests(self):
        """A valid token works, and missing or invalid tokens are rejected."""

    def test_invalid_host_is_rejected(self):
        """Requests with an unapproved host do not reach protected operations."""
