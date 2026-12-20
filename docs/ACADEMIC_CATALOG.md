# Independent academic catalog

## Current evidence note

Catalog models, APIs and validation are **IMPLEMENTED** in source; their existence does not establish complete **TESTED**, **VERIFIED** or **ACCEPTED** status. The owner has reported historical isolated registry and Stage 5 test passes, but full logs, exact test IDs and current-revision applicability have not been independently verified. See `IMPLEMENTATION_COMPLETION_TRACKER.md` for the five reported counts.

Subject uniqueness, cross-table tenant consistency, concurrent academic changes and database constraints require further isolated verification. Stage 5 is **INCOMPLETE and NOT ACCEPTED**, Stage 6 is **FROZEN**, and Gate B is **NOT APPROVED**. Earlier statements that tests or migrations had not run are historical development notes.


## Scope

The academic app owns tenant-scoped AcademicYear, Regulation, AcademicYearRegulation, Term, Programme, Course, Subject and ExamSession records. Tenant ownership uses a protected foreign key to the independent tenancy app. Department remains a text attribute in the source Attendance workflow; no separate department registry is introduced here. Evaluation papers, marking and other platform modules are excluded.

Programme references a regulation. Course references its programme and the same regulation. Terms belong to academic years. Exam sessions reference a year, programme and term and require an active year/regulation mapping. Subjects belong to a programme and optionally a course, source year and source term. A source term must match the source year when both are specified.

## Subject identity

The server normalizes codes using Unicode NFKC, trimming and uppercase, then permits ASCII letters, digits, dots, underscores, slashes and hyphens, starting with a letter or digit. The same stored canonical code is used by validation and database constraints.

For course-less Subjects, the unique key is tenant, programme and code where course is NULL. For course-specific Subjects, it is tenant, programme, course and code where course is not NULL. Both rules include inactive records. Course-less and course-specific records are separate scopes. Selection requires the exact Subject and matching scope; no automatic substitution occurs.

## Authorization and integrity

The API uses the Stage 2 session-bound membership. Reading requires academic.catalog.read and a recognized membership role. Creation and availability changes require academic.catalog.write, the examination administrator role and recent server-verified step-up. Tenant IDs are supplied by the server. Writes and audit events share a transaction; availability changes require a reason and matching version.

Service validation checks active parents and tenant consistency, course/programme/regulation relationships, date ranges and year/regulation mappings. Selection rechecks current availability. Database foreign keys protect referenced rows from ordinary deletion and partial unique constraints cover both Subject scopes. Cross-table tenant consistency is enforced in services, so direct ORM or SQL writes require separate controls. Database enforcement and concurrency remain unverified.

## API and UI

GET /api/v1/academic/catalog/{kind} lists tenant records. POST to the same path creates records with a values object. POST /api/v1/academic/catalog/{kind}/{id}/availability changes availability with active, version and reason. Kinds are years, regulations, year-regulations, terms, programmes, courses, subjects and exam-sessions.

GET /api/v1/academic/subjects returns currently selectable Subjects, optionally filtered by programme_id, course_id, academic_year_id and term_id. A caller requiring an explicitly course-less Subject must check the returned course_id or use the server-side resolve_subject service with course_id=None.

The /academic page provides Subject management and selection. Parent catalog records can be created through the authorized API. The page supports the existing Stage 2 login and step-up endpoints.

## Limitations

No data migration, backfill or legacy identifier mapping is included. Catalog records cannot be edited or deleted through these endpoints; availability changes preserve identifiers. Institutional catalog provisioning and any future change/correction workflow require review. The new migration, API, UI, authorization and tests have not been executed. Stage 2 credential enrollment, passkey/MFA interoperability, emergency approver configuration, exam/room scope validation, audit database protections, CSRF and concurrency verification remain pending. Retention schedules and sensitive-export approvals remain institutional decisions.