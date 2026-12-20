# ADMIEZO Attendance implementation completion tracker

## Owner-reported synthetic provisioning test execution

The owner reports that `apps.identity.test_stage5_synthetic_provisioning` completed in Windows PowerShell: **24 tests discovered and passed in 12.066 seconds**, and Django's system check reported no issues. The disposable Docker container identity, labels and tmpfs isolation and the PostgreSQL database/user identity were reported verified. The test database was absent beforehand, created for the run and destroyed afterward. Temporary environment variables were restored and password objects disposed. The provisioning command was not executed and no real accounts were created.

This is **owner-reported runtime verification evidence**, not a run independently observed by Codex. It does not establish full browser, production or operational verification. All outstanding technical and institutional limitations remain open. Stage 5 remains **INCOMPLETE and NOT ACCEPTED**, Stage 6 remains **FROZEN**, and Gate B remains **NOT APPROVED**.

## Latest owner-reported PowerShell execution

The owner reports that the approved focused Stage 5 batch was executed from Windows PowerShell 5.1 outside Codex: **65 tests passed in 72.034 seconds**, with Django system checks passing. The disposable PostgreSQL container and tmpfs storage, database identity and connection were reported verified; the Django test database did not exist before the run and was reported destroyed afterwards. Temporary environment variables were reported cleared. Migration authorization covered only the newly created disposable Django test database.

This is **PowerShell-reported execution evidence supplied by the owner**, not a test run performed or independently observed by Codex. The supplied summary does not establish individual test identities, source revision, or separate failure/error/skip counts. It does not close every concurrency, authorization, audit, browser, institutional policy or operational acceptance limitation below.

The assignment replacement version correction has been authored to carry the incremented version to its replacement; the owner-reported 65-test batch is recorded as the current reported result, subject to confirming test identities and revision. The earlier "authored; unexecuted" and stale-version notes below are preserved as historical descriptions and do not describe the latest reported execution or current source correction.

Stage 5 remains **INCOMPLETE and NOT ACCEPTED**; allocation correction and cancellation and open-session emergency assignment changes remain **BLOCKED**; Stage 6 remains **FROZEN**; Gate B remains **NOT APPROVED**.

## Current reconciliation: evidence and status

The latest PowerShell execution note above updates this reconciliation. Earlier dated or development statements below are retained as historical records and may describe an earlier state.

- **IMPLEMENTED** means source exists. **TESTED** requires evidence that a test was executed; the historical results below are owner-reported, not independently verified from logs. **VERIFIED** requires sufficient evidence for the particular requirement. **ACCEPTED** requires explicit owner acceptance. **BLOCKED** means a policy or prerequisite prevents progress. **FROZEN** means work must not continue.
- **IMPLEMENTED:** Initial room-session opening and reopening call the current allocation-usability validator. The reopening correction and its added tests remain **NOT VERIFIED** against independent execution evidence for the current revision.
- **IMPLEMENTED:** The allocation capability response reports correction/cancellation unavailable, and the management UI keeps them disabled. The latest frontend race-guard source review was **PASS for static inspection only**. TypeScript compilation, frontend runtime and browser behavior are **NOT VERIFIED**. The assignment catalog returns at most 200 tenant records and requires `allocations.read`; a valid assignment can be absent from the revocation selector.
- **BLOCKED:** Allocation correction/cancellation remain disabled by the unconditional shared backend guard until an approved evidence service exists and is verified. Free-text references do not establish evidence ownership, access, authenticity or provenance. Acceptable evidence types/sources; upload/review/access and separation of duties; retention/start events/legal holds/exceptions; and deletion approval/execution authority remain institutional decisions.
- **BLOCKED:** Open-session emergency assignment replacement and revocation remain disabled. The institution has identified Chief/Centre Superintendent and Examination Controller as authorities, but assignment administration, revocation, approved scope and separation of duties remain unresolved. Do not substitute broad roles.
- Stage 5 is **INCOMPLETE and NOT ACCEPTED**. Stage 6 Physical QR remains **FROZEN**. Gate B remains **NOT APPROVED**. Gate A remains bounded to the existing implementation authorization; this note grants no new approval.

### Owner-reported historical test evidence

| Group | Reported passed | Evidence status |
| --- | ---: | --- |
| Student registry | 10 | Owner-reported historical result; independent logs/revision not recovered |
| Session integration | 2 | Owner-reported historical result from before the reopening correction; not verification of later tests |
| Evidence guard | 4 | Owner-reported historical result; independent logs/revision not recovered |
| Remaining Stage 5 regression | 21 | Owner-reported historical result; individual outcomes not independently recovered |
| Allocation usability | 17 | Owner-reported historical result; distinct test IDs and revision not independently recovered |

These reports do not establish full requirement verification or Stage 5 acceptance. Earlier categorical statements below that no tests or migrations had run describe historical notes and must not be read as a current independent finding.

### Later owner-reported test executions

All entries below are owner-reported and **not independently verified**. Exact logs, test identities, environment and current-revision applicability remain unconfirmed. These are reported execution counts, not necessarily distinct test cases.

| Test group | Reported passed | Evidence status |
| --- | ---: | --- |
| Evidence guard | 7 | Owner-reported; not independently verified |
| Session integration | 10 | Owner-reported; not independently verified |
| Allocation usability | 17 | Owner-reported; not independently verified |
| Remaining Stage 5 regression | 21 | Owner-reported; not independently verified |

### Outstanding verification and environment

- **NOT VERIFIED:** Independent evidence for reopening tests on the current revision; HTTP structured conflicts and denial audit; CSRF and early middleware denials; tenant/object isolation; allocation, registration and eligibility races; preview/confirmation/revocation races; assignment and session concurrency; database constraints, cross-table tenant consistency and history integrity; frontend runtime, TypeScript compilation and isolated browser workflows.
- **BLOCKED:** Local frontend Next.js dependencies are absent. The identity, storage, localhost binding and synthetic data of a disposable PostgreSQL environment have not been confirmed. Do not connect to an unknown database or use production data.
- **BLOCKED:** Legacy workbook date/time/session mapping awaits authoritative institutional mapping. Institutional retention and export decisions remain outstanding. Historical migration is separately governed by Gate B.


Updated during Gate A implementation. This tracker records source implementation status, not runtime verification or deployment approval. The source Digital Evaluation repository is read-only. Gate B is not approved.

## Current institutional evidence decision status

**Evidence policy is institutionally unresolved.** The institution has not established:

1. Acceptable evidence document or record types, or approved evidence sources.
2. Roles allowed to upload, review or access evidence, including separation-of-duties requirements.
3. Retention periods and start events, legal holds and exceptions.
4. Who may approve evidence deletion and who may execute it.

The existing free-text reference does not establish evidence ownership, authorized access, authenticity or provenance. It is not verified evidence and does not satisfy the supporting-evidence requirement. The presence of a reference does not authorize or approve operational use.

**Evidence-backed allocation corrections and cancellations are NOT READY FOR OPERATIONAL ACCEPTANCE.** The shared allocation change service now rejects both operations after existing authorization and scope checks, before returning a prior result or mutating records. A free-text reference cannot bypass this guard. The guard is unconditional and must remain until an institutionally approved evidence service is implemented and verified. The owner reported four evidence-guard tests passed in an earlier isolated run and seven passed in a later run after S5-01 changes. These reports are not independently verified; exact logs, test identities, environment and applicability to the current revision remain unconfirmed. The unconditional backend guard remains active. Protected evidence handling, institutional decisions and separately authorized verification remain outstanding.

Stage 5 remains incomplete. Stage 6 remains frozen and authored but unverified. Gate B remains NOT APPROVED. Earlier implementation notes below are preserved as historical records; this status governs any contradictory wording.
## Earlier independent completion review (historical)

Open-session emergency replacement and revocation remain institutionally blocked. The institution confirmed Chief Superintendent / Centre Superintendent and Examination Controller as authority roles, but has not established who assigns or revokes their authority, who administers those assignments in software, separation of duties, or approved centre/examination scope rules. Existing grant logic and tests remain unchanged. A test-only broad scope validator is not evidence of institutional scope authorization.

Stage 5 change endpoints now use a dedicated denial-audit wrapper. For authenticated active tenant membership and an object verified to belong to that tenant, it records the action, outcome, target, supplied printable reason, and available examination, room and session IDs. Unverified client target identifiers and reasons are omitted when ownership cannot be established. Audit records have model timestamps. This is authored and unverified. CSRF middleware, Ninja authentication and schema-validation failures can occur before the wrapper and are not covered. Database or unexpected failures and positional argument variations also require review. Do not place secrets or unnecessary personal information in reasons.

Allocation correction/cancellation accepts a free-text supporting-evidence reference. The existing private_media module provides only an interface and no evidence ownership, access, immutable storage, authenticity or provenance service. The current reference is not verified and must not be represented as verified evidence. The reference remains in restricted change history; it was removed from general audit context. Evidence storage, authorization and provenance require further architecture and institutional decisions. No retention policy is assumed.

Existing authorization, tenant, student, registration, eligibility, room, capacity, assignment, QR-linked allocation, version and idempotency checks remain authored and unverified. Stage 6 remains frozen. The physical_qr relation is checked to prevent modification of a linked allocation; an isolated test database needs its existing schema, separately authorized migrations and synthetic data.

Additional unexecuted tests cover selected authorization denials, missing evidence, retry-key conflicts, denial auditing and session close/reopen snapshot history. They do not complete the required concurrency, session-state, preview, full audit or frontend matrix. Middleware auditing, protected evidence and those tests remain open. Stage 5 is not ready for acceptance; isolated verification requires separate authorization and acknowledgement of these known gaps.
## Emergency approval authority status

The institution identified Chief Superintendent / Centre Superintendent as the primary on-site authority and Examination Controller as the examination-level authority. They are confirmed institutional roles, not yet represented by distinct assignable Membership roles or scoped authority records in this application.

The current emergency approver setting is a role list and the scope-validator contract accepts tenant, exam and room only. It does not receive the approver identity or distinguish the scope of either authority. The application has no authoritative user-to-centre or user-to-examination approval assignment, and no approved provisioning or revocation mechanism for such assignments. The existing list must not be configured to treat a broad administrator or supervisor role as either authority. This is an implementation and configuration blocker, not a request to invent equal powers for both roles.

Open-session emergency replacement and revocation remain disabled. Safe integration still requires authoritative assignments and scope checks for each institutional role, approved provisioning, grant issuance and revocation, session reassociation, before/after history and atomic audit. The existing grant code has a 30-minute maximum, session-bound recipient, self-approval rejection, step-up, expiry and revocation checks. These are authored, not verified.

Pre-session assignment replacement/revocation and authorized allocation correction/cancellation remain authored and unverified. Closed-session assignment changes and open-session allocation changes are denied. A correction now permits the same seat number when the destination room changes and records both sides in audit. Registration, student, Subject and eligibility tenant consistency are also checked before allocation changes.

The frozen physical QR relation must be present in an empty isolated Stage 5 test database because allocation changes check for linked scans. Applying the existing QR schema in that isolated database requires separate authorization and must use synthetic data only. Stage 6 remains frozen.

Synthetic emergency-grant tests were authored for duration, expiry, revocation, self-approval, scope parameters and step-up. They use a test-only broad scope validator; they do not verify the confirmed institutional roles or their scopes. Concurrent replacements, end-to-end session reassociation, middleware denial auditing, detailed evidence provenance and the remaining Stage 5 test matrix are unimplemented or unverified. Legacy time and session conversion remains blocked on institutional mapping. At the time of this historical note, no test or migration had been run. Later owner-reported test executions and migration activity are recorded in the current reconciliation above; they are not independently verified.
## Earlier Stage 5 approved-policy implementation (historical)

The owner approved operating rules for assignment replacement/revocation and allocation correction/cancellation. Older entries below listing these rules as awaiting approval are historical. Pre-session supervisor assignment changes and pre-session administrator allocation changes are authored. Closed-session allocation changes require correction officer or supervisor and the separate allocations.correct.closed permission. Open-session allocation changes and closed-session assignment changes are denied.

Open-session emergency assignment replacement/revocation remains blocked until the approved grant approver configuration, authoritative scope validator and room-session assignment reassociation are integrated. Legacy workbook date/time/session mapping remains subject to institutional timezone, session label, examination matching and ambiguity decisions. The existing explicit XLSX format remains available.

All new paths remain unverified. Idempotency, concurrent mutations, scope, grant revocation, session snapshots, audit, CSRF, supporting evidence and frontend capability behavior require isolated testing. Authored tests cover only a subset; the full Stage 5 verification checklist remains outstanding. Stage 6 remains frozen pending Stage 5 verification and acceptance. Gate B remains not approved.
## Earlier Stage 5 blocker review (historical)

Assignment replacement and revocation before opening are authored for supervisors with dedicated permissions, fresh step-up, reason, version and retry key. Open-session changes are blocked by unconfigured emergency approver roles and authoritative scope validator plus missing session-assignment reassociation. The grant service contains 30-minute, expiry, revocation and scope checks, but this path has not been integrated or verified. Closed-session assignment changes are denied by approved policy.

Allocation correction and cancellation are authored before opening and after closure with their respective permissions, evidence reference, version, retry key, snapshots and history. Open-session changes are denied. Supporting evidence is a required reference; its authenticity and protected storage are not yet verified. Denial auditing uses the existing handler-level wrapper and does not yet capture every target and reason or middleware-level denial.

The allocation change service queries the frozen physical_qr relation when it is installed. For isolated Stage 5 database verification, provision an empty independent test database and include the existing physical_qr schema and its migration dependencies; do not load or migrate historical or production data. The schema must be available because silently skipping the relation could allow changes that conflict with an existing mapping. Applying migrations requires separate authorization.

A static defect was corrected so moving to the same seat number in a different room is not treated as an unchanged seat. Allocation audit context now includes before and after fields. No runtime verification was performed. Authored tests cover selected session denial and workbook alias cases, not the complete required test matrix. Existing Stage 5 verification checklist remains pending. Stage 6 remains frozen and Gate B is not approved.


## Approved baselines

- B-01 scoped static frontend and B-03 model count were closed. B-02 R-01–R-20 and B-04 R-21–R-32 were approved as planning baselines.
- B-05–B-21 and QR-OD-01–10 replacement requirements were approved as new planning requirements. Original historical wording and status were not recovered.
- QD-NEW-01–13 and P-01–P-10 remain owner-approved. Their full authoritative wording is in the owner conversation; do not infer missing text from identifiers.
- Gate A permits bounded standalone implementation. Gate B, historical migration and production deployment are not approved.

## Stage status

| Stage | Authored implementation | Incomplete or blocked | Status |
| --- | --- | --- | --- |
| 1 — Foundation | Independent Django/Ninja, Next.js, tenant and storage foundation, environment examples and dependency notes | Deployment, storage integration, package resolution and runtime verification | Authored; unverified |
| 2 — Identity | Session-bound membership, permissions, step-up verification, scoped emergency grant framework, audit events | Credential enrollment and recovery, grant approver and authoritative scope configuration, database-level audit protection | Partial; unverified |
| 3 — Academic catalog | Tenant-owned year, regulation, term, programme, course, Subject and exam-session models, services and UI; course-less uniqueness declarations | Database and concurrency checks; cross-table consistency outside services; academic administration extensions | Authored; unverified |
| 4 — Students and registration | Student records, eligibility review, registration, correction history, import preview and commit, UI | Import compatibility and validation verification, history protection and deployment limits | Authored; unverified |
| 5 — Rooms, invigilators and allocation | Room and profile management, assignment, allocation preview and confirmation, simulation, signed revocable preview state, XLSX preview, session open/close/reopen, closure snapshots and UI | Emergency assignment authority and scope, protected evidence and institutional policy, legacy mapping, audit and verification | Incomplete; evidence-backed corrections and cancellations NOT READY FOR OPERATIONAL ACCEPTANCE |
| 6 — Physical QR | Pending physical scan, session and assignment checks, USN association, tenant-scoped uniqueness, correction history, camera UI, authored migration and audit | Database and browser verification, provisioning, direct-write and immutable-history protections, retention policy, cross-stage integration | FROZEN; authored, unverified |
| 7 — Attendance operations | Room session lifecycle foundation only | Verification, photo/face flow, manual decisions, corrections, session enforcement, immutable decision history and related UI | Not started |
| 8 — Reports and support | No standalone reports workflow established in this tracker | Authorized scoped reports, snapshots, exports, private media integration, notification delivery and model provenance | Not started |
| 9 — Integration and verification preparation | Individual stage notes and authored test cases | End-to-end integration, dependency and configuration review, deployment preparation and independently authorized verification | Not started |

## Stage 5 earlier decisions and dependencies (historical)

- Forced assignment replacement requires approved emergency circumstances and grant-approval workflow, dedicated permission, recent step-up, scope, revocation, reason, session safeguards and audit.
- Assignment revocation requires approved circumstances before, during and after a session, including the distinction between ordinary and emergency unassignment.
- Allocation correction and cancellation require approved circumstances and authority for each session state. Closed-session correction requires separate authorization and preservation of the closure snapshot and history.
- Legacy XLSX rows containing date/time or session values remain rejected until the institution provides timezone, naive-date interpretation, session-label mapping, time matching, daylight-saving handling where relevant and ambiguity resolution.
- Session closure snapshots currently contain allocations and unresolved counts, not attendance decisions. Reopening is authored with a supervisor permission and history. Database-level immutability remains unverified.
- Signed previews are server-revocable and expire after 15 minutes in the authored implementation. Simulation creates no allocations but creates preview metadata and audit events.

## Remaining institutional decisions

- Retention periods, start events, legal holds, deletion exceptions and responsible authority for photos, biometric embeddings, QR records, attendance and audit evidence.
- Sensitive-export purposes, permitted fields and authorized recipient roles.
- Verified origin, licence, version, checksum and permitted use for each face-model asset. Unverified assets must not be deployed.
- Historical duplicate QR and Subject resolution, data ownership and mapping decisions belong to Gate B. No automatic historical migration is authorized.

## Verification plan requiring separate authorization

1. Review dependency licences and provenance, resolve pinned versions and generate reproducible lockfiles in an isolated environment.
2. Review and apply authored migrations only to a newly provisioned isolated test database after explicit authorization. Compare migration state to models and check constraints.
3. Execute unit and integration tests for membership, CSRF, step-up, grant revocation, tenant and object scope, import validation, uniqueness and concurrency.
4. Exercise session opening, closing and reopening, preserved snapshots and preview abandonment/confirmation races in isolated staging.
5. Test workbook bounds, formulas, ambiguous mappings and legacy rejection without production data.
6. Verify physical-first QR and attendance security end to end after implementation, including duplicate scans, cross-college reuse, conflicts, session scope and history.
7. Verify private storage, media authorization, notifications, exports, configuration, isolated credentials, networks, volumes and ports before deployment.
8. Obtain institutional retention and export approvals. Treat historical migration and deployment as separate decisions.

No tests, builds, migrations, database access, installations, Docker, services or Git operations are authorized by this tracker.
## Stage 6 implementation record

The prior tracker listed Stage 6 as not started. The physical_qr app now contains pending scan, association, correction, review, history and audit code, with an authored migration. The browser workspace uses the actual camera and BarcodeDetector. The exact payload is preserved separately from a normalized identifier. QR scanning and association do not record attendance decisions.

Files include backend/apps/physical_qr, frontend/src/components/physical-qr-workspace.tsx, frontend/src/app/physical-qr/page.tsx and docs/PHYSICAL_QR.md. Settings, API routing and home navigation were updated.

No migration or verification has run. Assigned-session authorization, duplicate races, correction history, closed-session retention, malformed QR payload handling, CSRF, database constraints and supported browsers require isolated verification. Direct database writes and bulk updates can bypass service normalization or instance-level history protections. Institutional retention schedules and Stage 5 assignment policies remain unresolved. Gate B remains unapproved.

## Stage 5 return and Stage 6 freeze

Stage 6 is frozen as owner-directed. Its existing code is preserved, authored and unverified. Do not resume it until Stage 5 is implemented, verified and accepted. Stage 7 has not started.

The Stage 5 source review found that legacy date/time/session rejection omitted some aliases recognized by the source parser. The legacy workbook guard now rejects non-empty recognized date, start-time, end-time and session aliases, including duplicate header occurrences. This is a static code correction and has not been executed. Authoritative conversion remains blocked on institutional mapping.

### Stage 5 verification checklist (prior status; pending execution)

All boxes are pending. Database setup, migrations, tests, builds and staging require separate authorization.

- [ ] Verify anonymous, inactive, revoked and wrong-role requests fail. Check explicit operation permissions, stale and valid step-up, CSRF, tenant-header conflicts and cross-tenant object IDs.
- [ ] Verify opening with assigned invigilator and permitted supervisor. Reject wrong room, exam, assignment, tenant, inactive membership and concurrent overlapping sessions.
- [ ] Verify closing only an open session with authorized actor and reason. Pending students remain unresolved. Verify closure snapshot, timestamp and audit are atomic.
- [ ] Verify reopening needs designated supervisor, separate permission, fresh step-up and reason. Test stale version, conflicting session, changed assignment, cross-tenant attempt and repeated close/reopen cycles.
- [ ] Confirm the original closure snapshot survives reopening and subsequent closure. Verify each lifecycle event, actor, reason, timestamp, audit denial and history access. Assess database-level update and deletion protections.
- [ ] Verify forced replacement and revocation remain denied while policy is unresolved. After policy approval and implementation, test permissions, roles, grant scope, expiry and revocation, reasons, active/closed sessions, conflicts and cross-tenant attempts.
- [ ] Verify allocation correction and cancellation remain denied while policy is unresolved. After policy approval and implementation, test roles, permissions, version races, session states, reasons, before/after history and closed-session safeguards.
- [ ] In an isolated PostgreSQL database, inspect migration/model state and exercise unique constraints, simultaneous seat/registration allocation, room capacity, overlapping sessions, assignment conflicts and rollback on audit failure.
- [ ] Verify simulation creates no allocations, reports all selected rows and requires complete signed confirmation. Race confirmation against changes to registration, eligibility, assignment, room, session and permission.
- [ ] Verify preview expiry, explicit revocation, cross-user and cross-tenant use, idempotent retries, different datasets, concurrent confirmation and abandonment.
- [ ] Exercise XLSX size and expansion limits, malformed files, formulas, duplicate headers and rows, foreign IDs, ambiguous legacy mappings and every date/time/session alias, including duplicate headers. Confirm unsupported rows cannot be committed.
- [ ] In an isolated browser, check room and invigilator forms, search, session controls, simulation, preview, import, history and errors, including accessibility and CSRF behavior.
- [ ] Verify audit records exclude workbook contents and unnecessary personal information, and include required actor, tenant, target, action, reason and outcome. Check audit access and retention against institutional policy.

### Owner decisions recorded before policy approval (historical)

- Forced assignment and emergency unassignment circumstances, grant approvers and operations permitted in each session state, while retaining P-01, P-02 and dedicated permissions.
- Ordinary assignment revocation circumstances and authority for pre-session, open and closed states.
- Allocation correction and cancellation circumstances and authority for each state, including closed-session separate authorization and preserved history.
- Legacy workbook timezone, naive-date interpretation, session-label and examination mapping, time matching, daylight-saving handling where relevant, and ambiguity resolution.
- Institutional retention, legal holds, deletion exceptions and sensitive-export policy remain separately unresolved.

Stage 5 is incomplete and unverified. Gate B remains not approved.
### Stage 5 focused concurrency and HTTP negative-test phase (historical, before reported execution)

Owner approved focused isolated tests. The new `test_stage5_concurrency_http.py` exercises concurrent opening, closing and reopening; one-winner/one-conflict outcomes; closure snapshot and history preservation; structured allocation conflict responses; tenant-header denial; unauthenticated denial; and CSRF denial. These are authored assertions, **not executed or verified results**. The owner-reported prior 55/55 focused batch predates this module and must not be counted as its result. The current Codex process lacks disposable PostgreSQL environment variables, so no test database target was confirmed here and no test was run. The module also authors a concurrent preview-confirmation check and a stale-assignment-version regression check. Related-record changes after session opening, pre-handler denial audit coverage, and broader assignment/preview race cases remain outstanding. Stage 5 remains INCOMPLETE and NOT ACCEPTED; Stage 6 remains FROZEN; Gate B remains NOT APPROVED.

**New static Stage 5 finding requiring correction before acceptance:** `assignment_changes.replace` checks only the current active assignment's numeric version, then creates the replacement at its default version 1 (`assignment_changes.py:45-48,69-72`; `models.py:51-55`). A second request using the old version 1 and a different invigilator can target the newly created assignment after the tenant lock is released. This is a stale-version authorization/concurrency defect, not an institutional-policy decision. A focused regression assertion is authored but unexecuted. Do not change the service until the defect and minimal correction are reviewed.




