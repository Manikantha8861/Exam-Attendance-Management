"""Runtime specification: execute only after an isolated probe harness is authorized."""
import unittest


@unittest.skip("BLOCKED: isolated TLS probe harness and certificates not yet implemented")
class MTLSRuntimeSpecification(unittest.TestCase):
    def test_missing_client_certificate_is_rejected(self):
        """Django TLS handshake must reject a connection without a client certificate."""

    def test_untrusted_or_expired_client_certificate_is_rejected(self):
        """Django TLS handshake must reject untrusted and expired client certificates."""

    def test_wrong_source_with_valid_client_certificate_is_rejected(self):
        """A peer other than Caddy must not reach the Django application."""

    def test_wrong_backend_ca_or_hostname_is_rejected(self):
        """Caddy must reject a backend with the wrong CA or DNS identity."""

    def test_plaintext_backend_connection_is_rejected(self):
        """No plaintext Gunicorn listener may accept application requests."""
