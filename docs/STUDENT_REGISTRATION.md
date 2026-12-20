# Student Master and examination registration

## Current evidence note

Student, eligibility, registration and import source is **IMPLEMENTED**. The owner reported 10 student-registry tests passing historically in isolation; the underlying full log, test IDs, environment and current-revision applicability have not been independently verified. The other four reported test groups and counts are recorded in `IMPLEMENTATION_COMPLETION_TRACKER.md`. A reported pass does not by itself make the workflow **VERIFIED** or **ACCEPTED**.

Opening and reopening source now revalidates active allocations against current registration and eligibility rules; later reopening tests are **NOT VERIFIED**. Related-record changes during an already-open session, tenant consistency, concurrency, database history protection and HTTP/denial-audit behavior remain outstanding. Stage 5 is **INCOMPLETE and NOT ACCEPTED**, Stage 6 remains **FROZEN**, and Gate B is **NOT APPROVED**.


The independent student_registry app owns students, eligibility reviews, registrations, correction history and import batches. All records belong to the authenticated tenant. There are no attendance, allocation or QR writes.

## Academic and identity rules

USN is normalized with NFKC, trimming and uppercase. A tenant may have only one canonical USN, including inactive students. Student academic year, programme and optional course must be active and consistent with the regulation mapping. Student corrections require a reason, version and recent step-up and retain before/after history.

An examination must match the student's year and programme. A course-specific Subject must match the student's course; a course-less Subject is programme-scoped. The catalog revalidates active relationships, year and term. A recorded student semester must match the Subject semester. No student or Subject is substituted.

An authorized reviewer records eligibility explicitly. Only a current eligible review permits registered status. Any student correction invalidates the prior review by version. Eligibility changes do not rewrite existing registrations; the response flags whether current eligibility still supports registration. Registration corrections preserve the original snapshot and record status changes and reasons.

## API and permissions

Under /api/v1/registry, students and registrations support paginated reads. Student creation, correction and history require students.write, students.correct and students.history respectively. Reads require students.read. Registration reads and eligibility reads require registrations.read. Creation, correction, history, eligibility review and import require registrations.write, registrations.correct, registrations.history, registrations.eligibility and registrations.import respectively.

Mutations require recent step-up. Examination administrators perform student and registration changes; examination supervisors may also review eligibility. Import requires both registrations.import and registrations.write. Permissions are explicit membership entries, not inferred from role.

## Workbook import

The XLSX template retains the source headers and adds an optional Subject ID. The operator selects the examination explicitly. Exam Name must match if supplied. The legacy Exam Code is informational because the independent ExamSession has no code field. USN and Subject Code must be text. The server checks all rows, including duplicate keys, active academic scope and current eligibility. A unique exact scoped code can resolve automatically. Multiple matching Subjects require an explicit ID. Workbook eligibility cannot establish or change an eligibility review.

Preview batches are server-side, actor- and tenant-bound, expire after 15 minutes, and pin resolved identities and versions. Commit accepts only the batch ID, revalidates every row and writes all registrations and audit events in one transaction. A committed batch can be retried without duplicating records. Changed or invalid data requires a new preview. Existing registrations require the separate correction workflow.

Workbook size, expansion, columns and row counts are bounded. Formula cells and unknown columns are rejected. The application does not store uploaded files. Preview rows and correction history contain personal data; retention and deletion require institutional policy. Configure request-size limits at the deployment boundary.

## Verification and limitations

Models and migrations are authored only. PostgreSQL constraints, locking, CSRF, file parsing and authorization require isolated verification. Cross-table tenant consistency depends on services and requires additional database controls for direct writes. History is protected by application access boundaries, not database immutability. Credential enrollment and recovery, emergency scope configuration, audit database protections, private storage, institutional retention and export policy remain outstanding. No historical migration or backfill is included.