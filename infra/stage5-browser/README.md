# Stage 5 isolated browser infrastructure — authored, not verified

This configuration is test-only. Do not start it until static review and runtime
execution are separately authorized. Stage 5 remains incomplete and not accepted;
Stage 6 is frozen; Gate B is not approved.

## Security and prerequisites

Caddy publishes HTTPS on 127.0.0.1:8443. Its fixed source address on the
proxy-backend network is 172.29.241.2; Django is 172.29.241.3. A conflicting
subnet must cause startup to stop, not a fallback to wildcard proxy trust.
Gunicorn has one TLS listener, requires a client certificate signed by the
dedicated Caddy-client CA, and only recognizes forwarded scheme headers from
Caddy's address. The first Django middleware also checks that peer and the exact
forwarded scheme. This design trusts the Docker host, network administration
and the Caddy client private key; it is not protection against a compromised
host or stolen key.

Prepare a restricted directory outside the project and set STAGE5_SECRETS_DIR
to that directory for Compose. Do not use real credentials. The following
files must exist there, protected by the host's access controls:

- browser-cert.pem and browser-key.pem: localhost HTTPS server certificate/key.
- django-server-ca.pem, django-server-cert.pem and django-server-key.pem:
  backend server CA and leaf; the leaf must contain DNS SAN django.
- caddy-client-ca.pem, caddy-client-cert.pem and caddy-client-key.pem: dedicated
  client CA and its Caddy client leaf with client-auth usage.
- django-secret-key, db-bootstrap-password, db-migration-password, db-password and
  totp-encryption-key: independently
  generated test-only values. The TOTP key must be a valid Fernet key.

Use separate CAs for browser, backend server and Caddy client identity. Issue
only the test Caddy client certificate from the dedicated client CA. Keep all
CA signing keys offline, outside images and outside the project. Trust the
browser CA only in an isolated test browser profile. Do not capture the secret
files or environment in logs. Check host file ACLs and effective container
read permissions before use. Caddy and Django secret mounts are read-only.
Compose file-backed secrets do not themselves guarantee protection from a
Docker administrator or privileged local user.

The application settings require ATTENDANCE_ENV=test, exact localhost host and
origin, and the new postgres service on port 5432 with the configured
test-only database/user. Database names alone do not prove isolation. Before
application access use the host, filesystem and database checks in
ISOLATION_CHECK_DESIGN.md. Host metadata alone does not establish effective
storage or database identity. This stack is authored and unverified.
The existing Stage 5 disposable PostgreSQL container must not be attached,
modified, inspected as part of this stack, removed, or reused.

The existing Windows-only synthetic provisioning command targets a different
database and cannot be used with this stack as written. Synthetic provisioning,
migrations, image builds, runtime startup and browser verification each need
separate authorization and a reviewed procedure. Do not copy production data.

## Database identity separation — authored, not verified

The official PostgreSQL image initializes an empty PGDATA at first startup and
runs the read-only mounted postgres-init-roles.sh during initialization. It
will not automatically rerun that script against an initialized data directory.
Use only the separate new tmpfs database; never apply it to the existing Stage 5
container. First startup itself requires separate authorization.

Compose starts with stage5_browser_bootstrap. The initializer creates restricted
stage5_browser_migrator and stage5_browser_user roles, makes the migrator schema
owner and installs a restricted instance-reading function. Normal Django
receives only the runtime database credential. The migration process receives
its own credential and verifies the connection used to migrate. After schema
changes the runner assigns rights to named tables and sequences. New objects
do not inherit runtime DML grants. See MIGRATION_PROCEDURE.md for invocation,
authorization boundaries, privileges and cleanup.

## Runtime verification after separate authorization

- Inspect effective Compose configuration and image build contexts without
  displaying secrets. Verify only 127.0.0.1:8443 is published and only the
  intended containers join each private network.
- Verify no plaintext Gunicorn listener exists. Test TLS without a client
  certificate, with an untrusted/expired client certificate, and with a valid
  client certificate from the wrong source IP. All must fail before the
  application is usable. Test Caddy failure against an untrusted backend CA
  or wrong backend DNS name.
- Send forged Forwarded and X-Forwarded headers through Caddy and verify
  Django sees the expected scheme and host. Check secure session/CSRF cookies,
  missing and invalid CSRF tokens, and authenticated access without bypasses.
- Confirm postgres uses tmpfs for its actual PGDATA, has no host-published port
  or persistent/anonymous data volume, and receives no production data.
- Rotate leaf certificates through a separately authorized controlled restart;
  replace the client CA if its signing key is compromised.

The three test files in tests/ are executable specifications, currently skipped
until their isolated probe harness is implemented. Their presence is not a
runtime security result.

## Future certificate preparation and startup

Only after separate authorization, on a trusted local host:

1. Create an access-restricted directory outside this project. Generate three
   independent test CAs there: a browser CA, a Django-server CA, and a
   Caddy-client CA. Never use a production CA. Keep each CA signing key
   outside running containers and restrict its host ACL.
2. Issue a server-auth leaf for localhost from the browser CA, a server-auth
   leaf with DNS SAN django from the Django-server CA, and a client-auth leaf
   for Caddy from the dedicated Caddy-client CA. Verify each chain, intended
   extended key usage, DNS SAN, expiry and key/certificate match. Place only
   the runtime files listed above in the restricted secrets directory; do not
   put CA signing keys there if that directory is used as a mount source.
3. Generate independent nonproduction Django, database and Fernet secrets in
   that directory. Limit file access; do not echo values or write them to the
   project. Confirm the required runtime containers can read only their own
   mounted secrets. Trust the browser CA only in a dedicated test profile.
4. Before any separately approved build, use build-stage5.ps1. It validates
   both primary contexts and the stage5infra named context, reviews the pinned
   fingerprints for Dockerfiles, ignore files and dependency inputs, and
   stages only scanned bytes in an external snapshot. It passes the reviewed
   Compose file, explicit project name, an empty interpolation file, and only
   the django and frontend targets. Direct Docker builds and startup that
   builds images bypass the gate and are prohibited in this workflow.
5. The allowlist excludes local dependencies, caches, media, credentials,
   repository metadata and unlisted root files. Reparse points, unexpected
   source entries, non-text content and files above 4 MiB fail validation.
   The bounded patterns cannot prove all secrets absent, particularly when
   encoded or split. Windows read handles limit in-place updates while
   building. The snapshot still requires a trusted operator and build host.
6. After separate authorization, start only the new PostgreSQL service
   without building. PostgreSQL initializes its tmpfs database at startup.
   Record the new immutable IDs. Do not inspect or attach the previous
   disposable container.
7. Verify the selected container, actual process storage and database
   identity before authorizing a migration. Follow MIGRATION_PROCEDURE.md.
   Migration rechecks its own database connection. Stage 6 migration and
   workflows are outside this runbook.
8. Review effective grants and verify mTLS and proxy boundaries before
   authorized application writes and browser workflows.

Files mounted by Compose should be treated as readable by the Docker host and
Docker administrators. Do not grant untrusted local users access to the
secrets directory, Docker daemon or running containers.