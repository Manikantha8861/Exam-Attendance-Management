"""Runtime specification: inspect only the separately approved disposable stack."""
import unittest


@unittest.skip("BLOCKED: Docker/database isolation probe harness not yet implemented")
class NetworkAndDatabaseSpecification(unittest.TestCase):
    def test_only_caddy_is_published_on_loopback(self):
        """Only Caddy's HTTPS port is host-published, bound to 127.0.0.1."""

    def test_network_membership_and_backend_non_exposure(self):
        """Only intended services join each network; backend and database ports are unpublished."""

    def test_postgres_data_is_tmpfs_and_disposable(self):
        """Verify actual PGDATA mount, no persistent/anonymous data volume and no host port."""

    def test_django_reaches_only_expected_disposable_database(self):
        """Verify actual server/database/user identity and container network binding."""
