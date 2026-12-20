# Stage 5 disposable database operation

Authored and unexecuted. Use only after the respective build, database
startup, host inspection and read-only or migration operation have separate
authorization. The commands below are the intended operation contract.
Do not run them against, attach to, or reset an existing disposable database.

## Identities and privileges

The official image initializes an empty PGDATA once. The initializer creates
the restricted roles, revokes public access to the application database and
schema, and assigns public schema ownership to stage5_browser_migrator. It
does not rerun on an initialized data directory. Initialization failures
require review of the exact new disposable instance. Never delete or reset a
database to make initialization run again.

- Bootstrap exists only for initialization and owns the identity-reading
  function. Django never uses this role.
- The migration role owns the schema and creates and alters objects there.
  It has no superuser, database creation, role creation, replication, bypass
  RLS, or parent-role grants. The retained Stage 1–5 app migration sources
  declare standard Django model creation and constraints. Django adds its
  migration recorder, indexes, sequences, content types and permissions.
  The runner excludes apps.physical_qr. No raw SQL, RunPython or extension
  operations were identified in the five retained application migration
  directories. Installed Django dependency migrations and actual grants still
  require authorized execution review.
- The runtime role uses public schema USAGE. After migration, the runner
  checks ownership and grants only the listed rights on named tables and
  USAGE on their associated insert sequences. It grants no privilege on the
  migration recorder. Audit and history rows receive SELECT and INSERT only.
  Updates on certain otherwise read-only tables are column-scoped because
  PostgreSQL row locks require an UPDATE privilege. Only Django sessions
  receive DELETE, for session teardown and expiry. Future objects receive no
  automatic rights. Objects owned by another role cause denial. Existing
  ACLs are not assumed to have been removed by these grants. Auditing actual
  role and object ACLs is mandatory before accepting the runtime environment.

## Exact operator invocation

From the project root in Windows PowerShell, after separate authorization,
start only the **new** Compose postgres service. Keep Django and every other
database network peer absent. Obtain the exact new container ID and PostgreSQL
image ID from the authorized creation record. Use the backend image ID from
the authorized build record. The variables below carry those recorded IDs,
never credentials. Set STAGE5_SECRETS_DIR to the approved external test secret
directory in the operator's process. Use distinct secret files without BOM
or embedded newlines. Reject an unresolved or unsupported Docker bind path.

```powershell
& .\infra\stage5-browser\inspect-postgres-host.ps1 -Phase PreStart
# Stop unless separately authorized startup of the new database has succeeded.
& .\infra\stage5-browser\invoke-stage5-database.ps1 -Operation Verify `
    -PostgresContainerId $NewPostgresId -PostgresImageId $ApprovedPostgresImageId `
    -BackendImageId $ApprovedBackendImageId
# Stop unless Verify exited 0 and this exact migration has separate approval.
& .\infra\stage5-browser\invoke-stage5-database.ps1 -Operation Migrate -AuthorizeMigration `
    -PostgresContainerId $NewPostgresId -PostgresImageId $ApprovedPostgresImageId `
    -BackendImageId $ApprovedBackendImageId
# Stop unless exit 0 and the exact job container was cleaned up.
& .\infra\stage5-browser\invoke-stage5-database.ps1 -Operation Verify `
    -PostgresContainerId $NewPostgresId -PostgresImageId $ApprovedPostgresImageId `
    -BackendImageId $ApprovedBackendImageId
```

Check the exit code after each invocation. Verify uses the runtime password.
Migrate mounts the migration password and test Django secret read-only and
reads them in the one-shot process. The normal Django service mounts neither
the migration nor bootstrap password. PostgreSQL mounts both during
initialization because the first-start script creates the roles. Those mounts
remain accessible to the trusted Docker host for the lifetime of that
container. Neither Caddy nor the frontend receives database credentials.

The process uses the exact backend image ID, publishes no ports, drops
capabilities and starts the fixed Python operation only. It shares the chosen
PostgreSQL network namespace and uses 127.0.0.1:5432 with no DNS fallback.
Both modes require a completed SCRAM authentication exchange.
Migration settings refuse normal application startup. The argument check is
an accidental-use guard. The credential mounts and private namespace enforce
the operational boundary. See ISOLATION_CHECK_DESIGN.md for identity checks
and the trust model.

## Failure and completion

Missing evidence, unexpected peers, instance changes, rejected credentials,
connection loss or nonzero exit halt the workflow. The coordinator does not
retry. It polls the exact one-shot ID for up to ten minutes for migration or
30 seconds for Verify, subject to bounded Docker client calls. In cleanup, it
verifies the returned job ID, name and operation label, then stops that job
if necessary and removes only that ID. No volumes, networks, databases or
PostgreSQL containers are removed. Removing the job releases its credential
mounts and clears the process environment. Keep the original secret files
under their host access controls.

If the daemon is unreachable or a create response was lost, cleanup can be
incomplete. Do not remove anything by name alone. A separately authorized
operator must establish the exact new operation container ID and label before
stopping or removing it. Treat nonzero, timed-out or interrupted migration as
potentially partially applied. Inspect the identified instance's migration
state and grants with separate authorization before any retry. The migration
and the privilege transaction are distinct, so a grant failure can follow
committed schema changes. Never roll back by recreating a database.

Record the approved input fingerprints, image and container IDs, operation
mode, timestamp and exit status. Keep Docker payloads, secrets and statement
logs out of the record. Before browser operations, verify the effective grants,
row-lock permissions, authenticated table operations, lack of runtime DDL,
and schema and instance identity in the approved isolated environment.
