"""One-shot database verifier and migration runner for the isolated browser stack."""
import os
import re
import sys
from pathlib import Path

DATABASE = "stage5_browser_disposable"
HOST = "127.0.0.1"
DATA_PATH = "/var/lib/postgresql/data/pgdata"
ROLES = {"verify": "stage5_browser_user", "migrate": "stage5_browser_migrator"}
# The fixed, bootstrap-owned function is granted only to the two Stage 5 roles.
IDENTITY = """
SELECT current_database(), session_user, current_user,
       host(inet_server_addr()), inet_server_port(),
       current_setting('server_version_num')::integer, cluster_id, started, data_path,
       NOT (r.rolsuper OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication OR r.rolbypassrls)
         AND NOT EXISTS (SELECT 1 FROM pg_catalog.pg_auth_members m WHERE m.member = r.oid)
FROM stage5_identity.read_instance()
JOIN pg_catalog.pg_roles r ON r.rolname = session_user
"""


def read_secret(name):
    value = Path("/run/secrets", name).read_text(encoding="utf-8").rstrip("\r\n")
    if not value or value != value.strip() or any(c in value for c in "\n\r\0"):
        raise RuntimeError("Invalid secret file")
    return value


def require_identity(connection, expected):
    with connection.cursor() as cursor:
        cursor.execute(IDENTITY)
        if cursor.fetchall() != [expected]:
            raise RuntimeError("PostgreSQL identity mismatch")


# Explicit application table grant policy for the reviewed Stage 1–5 schema.
# Django login updates last_login. Tenant resolution also uses row locks, which
# need UPDATE permission on at least one column of the locked relation.
MUTABLE_TABLES = (
    "academic_academicyear", "academic_regulation", "academic_academicyearregulation",
    "academic_term", "academic_programme", "academic_course", "academic_subject",
    "academic_examsession", "student_registry_student", "student_registry_eligibility",
    "student_registry_examregistration", "student_registry_importbatch",
    "exam_allocation_invigilator", "exam_allocation_room", "exam_allocation_examroom",
    "exam_allocation_assignment",
    "exam_allocation_allocationpreview", "exam_allocation_roomsession",
    "identity_accesssession", "identity_attemptwindow", "identity_webauthnchallenge",
    "identity_emergencygrant",
)
APPEND_ONLY = (
    "identity_auditevent", "student_registry_studentchange",
    "student_registry_registrationchange", "exam_allocation_change", "exam_allocation_confirmation", "exam_allocation_allocation",
)
READ_ONLY = (
    "auth_group", "auth_group_permissions", "auth_permission", "auth_user_groups",
    "auth_user_user_permissions", "django_content_type",
)
COLUMN_UPDATES = {
    "auth_user": ("last_login",),
    "tenancy_tenant": ("updated_at",),
    "tenancy_membership": ("updated_at",),
    "identity_authenticator": ("last_totp_counter", "sign_count"),
    "exam_allocation_allocation": ("updated_at",),
}


def grant_runtime_access(connection):
    from psycopg import sql

    policy = {table: ("SELECT", "INSERT", "UPDATE") for table in MUTABLE_TABLES}
    policy.update({table: ("SELECT", "INSERT") for table in APPEND_ONLY})
    for table in (*READ_ONLY, *COLUMN_UPDATES):
        policy.setdefault(table, ("SELECT",))
    policy["django_session"] = ("SELECT", "INSERT", "UPDATE", "DELETE")
    runtime = sql.Identifier(ROLES["verify"])
    with connection.transaction(), connection.cursor() as cursor:
        for table, grants in policy.items():
            cursor.execute(
                """SELECT pg_get_userbyid(relowner) FROM pg_class
                   WHERE oid = to_regclass(%s) AND relkind = 'r'""",
                (f"public.{table}",),
            )
            if cursor.fetchone() != (ROLES["migrate"],):
                raise RuntimeError("Missing or unexpected table owner")
            relation = sql.Identifier("public", table)
            cursor.execute(sql.SQL("GRANT {} ON TABLE {} TO {}").format(
                sql.SQL(", ").join(map(sql.SQL, grants)), relation, runtime,
            ))
            columns = COLUMN_UPDATES.get(table)
            if columns:
                cursor.execute(sql.SQL("GRANT UPDATE ({}) ON TABLE {} TO {}").format(
                    sql.SQL(", ").join(map(sql.Identifier, columns)), relation, runtime,
                ))
            if "INSERT" in grants and table != "django_session":
                cursor.execute(
                    """SELECT n.nspname, c.relname, pg_get_userbyid(c.relowner)
                       FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                       WHERE c.oid = pg_get_serial_sequence(%s, 'id')::regclass""",
                    (f"public.{table}",),
                )
                sequence = cursor.fetchone()
                if sequence:
                    schema, name, owner = sequence
                    if (schema, owner) != ("public", ROLES["migrate"]):
                        raise RuntimeError("Unexpected sequence owner")
                    cursor.execute(sql.SQL("GRANT USAGE ON SEQUENCE {} TO {}").format(
                        sql.Identifier(schema, name), runtime,
                    ))


def main():
    _, mode, cluster_id, started = sys.argv
    role = ROLES[mode]
    if not re.fullmatch(r"[0-9]{1,20}", cluster_id) or not re.fullmatch(r"[0-9]{1,12}", started):
        raise RuntimeError("Missing instance evidence")
    if any(name.startswith("PG") for name in os.environ):
        raise RuntimeError("Unexpected libpq environment")
    expected = (DATABASE, role, role, HOST, 5432, 160016, cluster_id, int(started), DATA_PATH, True)
    password = read_secret("stage5_db_credential")

    if mode == "verify":
        import psycopg

        with psycopg.connect(
            hostaddr=HOST, port=5432, dbname=DATABASE, user=role, password=password,
            connect_timeout=5, require_auth="scram-sha-256",
            options="-c default_transaction_read_only=on -c statement_timeout=5000",
        ) as connection:
            require_identity(connection, expected)
        return

    os.environ.update(
        ATTENDANCE_ENV="test",
        ATTENDANCE_INSECURE_LOCAL_HTTP="0",
        DJANGO_SETTINGS_MODULE="attendance_core.settings_stage5_browser_migrations",
        DJANGO_SECRET_KEY=read_secret("django_secret_key"),
        DJANGO_ALLOWED_HOSTS="localhost",
        DJANGO_CSRF_TRUSTED_ORIGINS="https://localhost:8443",
        POSTGRES_DB=DATABASE,
        POSTGRES_HOST=HOST,
        POSTGRES_PORT="5432",
        POSTGRES_USER=role,
        POSTGRES_PASSWORD=password,
    )
    sys.argv[1:] = ["migrate"]
    sys.path.insert(0, "/app")
    import django
    from django.core.management import call_command
    from django.db import connections
    from django.db.backends.signals import connection_created

    def check_new_connection(sender, connection, **kwargs):
        if connection.alias != "default":
            raise RuntimeError("Unexpected database alias")
        try:
            require_identity(connection.connection, expected)
        except Exception:
            connection.connection.close()
            raise

    connection_created.connect(check_new_connection, weak=False)
    django.setup()
    with connections["default"].cursor() as cursor:
        # The checked physical connection also holds this operation's lock.
        cursor.execute("SELECT pg_try_advisory_lock(1937007216, 51)")
        if cursor.fetchone() != (True,):
            raise RuntimeError("Another Stage 5 migration owns the lock")
    original = connections["default"].connection
    # Refuse reconnects rather than lose the advisory lock or accept a new session.
    def refuse_reconnect(sender, connection, **kwargs):
        if connection.connection is not original:
            connection.connection.close()
            raise RuntimeError("Migration connection changed")

    connection_created.connect(refuse_reconnect, weak=False)
    try:
        require_identity(original, expected)
        call_command("migrate", database="default", interactive=False, skip_checks=True, verbosity=0)
        if connections["default"].connection is not original:
            raise RuntimeError("Migration connection changed")
        require_identity(original, expected)
        grant_runtime_access(original)
        require_identity(original, expected)
    finally:
        connections.close_all()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # Do not surface driver parameters, SQL, file contents or secrets.
        print("Stage 5 database operation failed.", file=sys.stderr)
        sys.exit(1)
