#!/bin/sh
# Sourced by the official image only when a new PGDATA is initialized.
# Test-only roles; do not print the passwords or enable SQL statement logging.
set -eu
[ "${POSTGRES_DB:-}" = stage5_browser_disposable ]
[ "${POSTGRES_USER:-}" = stage5_browser_bootstrap ]
[ -s /run/secrets/db_migration_password ]
[ -s /run/secrets/db_password ]
STAGE5_MIGRATION_PASSWORD=$(cat /run/secrets/db_migration_password)
STAGE5_RUNTIME_PASSWORD=$(cat /run/secrets/db_password)
[ -n "${POSTGRES_PASSWORD:-}" ] && [ -n "$STAGE5_MIGRATION_PASSWORD" ] && [ -n "$STAGE5_RUNTIME_PASSWORD" ] || exit 1
[ "$POSTGRES_PASSWORD" != "$STAGE5_MIGRATION_PASSWORD" ] &&
    [ "$POSTGRES_PASSWORD" != "$STAGE5_RUNTIME_PASSWORD" ] &&
    [ "$STAGE5_MIGRATION_PASSWORD" != "$STAGE5_RUNTIME_PASSWORD" ] || exit 1
export STAGE5_MIGRATION_PASSWORD STAGE5_RUNTIME_PASSWORD
# Suppress statement and parameter logging for this bootstrap session. Defer
# substantive diagnostics to a separate controlled review, never print SQL.
if ! PGOPTIONS='-c log_statement=none -c log_min_error_statement=panic -c log_min_messages=panic -c log_duration=off -c log_min_duration_statement=-1' \
    psql --no-psqlrc --quiet --set ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" >/dev/null 2>&1 <<'SQL'
\getenv migration_password STAGE5_MIGRATION_PASSWORD
\getenv runtime_password STAGE5_RUNTIME_PASSWORD
BEGIN;
CREATE ROLE stage5_browser_migrator LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'migration_password';
CREATE ROLE stage5_browser_user LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'runtime_password';
REVOKE ALL ON DATABASE stage5_browser_disposable FROM PUBLIC;
GRANT CONNECT ON DATABASE stage5_browser_disposable TO stage5_browser_migrator, stage5_browser_user;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
ALTER SCHEMA public OWNER TO stage5_browser_migrator;
GRANT USAGE ON SCHEMA public TO stage5_browser_user;
-- The migration runner grants access only to named Stage 1–5 objects after
-- checking ownership. New objects do not inherit application DML grants.
REVOKE CONNECT ON DATABASE postgres, template1 FROM PUBLIC;
-- Expose only fixed instance metadata to the two restricted roles.
CREATE SCHEMA stage5_identity AUTHORIZATION stage5_browser_bootstrap;
REVOKE ALL ON SCHEMA stage5_identity FROM PUBLIC;
GRANT USAGE ON SCHEMA stage5_identity TO stage5_browser_migrator, stage5_browser_user;
CREATE FUNCTION stage5_identity.read_instance()
RETURNS TABLE (cluster_id text, started bigint, data_path text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $identity$
    SELECT system_identifier::text,
           -- Match the filesystem probe's postmaster lock-file epoch. The
           -- SQL startup timestamp is recorded later during initialization.
           split_part(pg_read_file('postmaster.pid', 0, 2048), chr(10), 3)::bigint,
           current_setting('data_directory')
    FROM pg_control_system()
$identity$;
REVOKE ALL ON FUNCTION stage5_identity.read_instance() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION stage5_identity.read_instance() TO stage5_browser_migrator, stage5_browser_user;
COMMIT;
SQL
then
    unset STAGE5_MIGRATION_PASSWORD STAGE5_RUNTIME_PASSWORD
    printf '%s\n' 'Stage 5 role initialization failed.' >&2
    exit 1
fi
unset STAGE5_MIGRATION_PASSWORD STAGE5_RUNTIME_PASSWORD
