# ADMIEZO Attendance

## Current project status

The Stage 1 scope and verification statements below are historical foundation notes. Later source contains identity, academic catalog, student registry and Stage 5 allocation/session functionality; source presence means **IMPLEMENTED**, not necessarily **TESTED**, **VERIFIED** or **ACCEPTED**. The owner has reported historical isolated test passes; complete logs and current-revision applicability have not been independently verified. See `docs/IMPLEMENTATION_COMPLETION_TRACKER.md` for the five reported counts and outstanding verification.

Stage 5 is **INCOMPLETE and NOT ACCEPTED**. Allocation correction/cancellation and open-session emergency assignment changes remain **BLOCKED**; Stage 6 is **FROZEN** and Gate B is **NOT APPROVED**. Next.js dependencies are absent and a safe disposable PostgreSQL target has not been confirmed. No historical migration or deployment is authorized by this note.


Independent Attendance application foundation.

## Stage 1 scope

The backend provides Django Ninja configuration, a tenant membership model and a fail-closed tenant authorization helper. The frontend provides a Next.js application shell. Authentication entry points, academic and Attendance workflows, emergency grants and protected storage adapters remain to be implemented in later stages.

## Configuration

Copy the variable names from .env.example into an isolated environment using the deployment's secret manager. The example contains placeholders only. Environment files are not loaded automatically. Configure a dedicated PostgreSQL database and private storage before any separately authorized execution.

DJANGO_API_URL is the private backend origin used by the frontend's same-origin API rewrite. Allocate independent ports and resources before deployment.

## Safety

No historical data transfer or backfill is included. Never point this application at production resources during isolated verification. Schema migrations are provided as source files and must be reviewed before separately authorized execution.

## Verification status

No tests, builds, migrations, database operations or services have been run for this foundation.
