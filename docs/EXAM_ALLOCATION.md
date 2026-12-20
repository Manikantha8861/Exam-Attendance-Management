# Stage 5 current implementation status

## Current reconciliation: implementation and verification

This current note takes precedence over older historical development notes below; those notes are preserved.

**IMPLEMENTED, NOT YET VERIFIED:** Opening and reopening both call the current allocation-usability validator. Reopening's later authored tests have not been shown to run. The capability endpoint reports allocation changes unavailable. Frontend capability and assignment-operation race guards received a **PASS in the latest static source review only**; TypeScript compilation, frontend runtime and browser behavior remain **NOT VERIFIED**. Revocation selection uses a catalog limited to 200 tenant records and requiring `allocations.read`.

**BLOCKED:** Correction and cancellation remain disabled by the unconditional backend guard. A free-text evidence reference is not verified evidence. The institution has not established acceptable types/sources; upload, review and access roles and separation of duties; retention periods/start events/legal holds/exceptions; or deletion approval and execution authority. Open-session emergency assignment replacement/revocation remain disabled pending approved authority assignment, administration, revocation, scope and separation-of-duties rules and required integration.

**Owner-reported historical test results, not independently verified from logs:** student registry 10 passed; session integration 2 passed before the reopening correction; evidence guard 4 passed; remaining Stage 5 regression 21 passed; allocation usability 17 passed. Exact test IDs, execution environment and current-revision applicability remain unresolved. These reports do not establish **VERIFIED** requirements or **ACCEPTED** Stage 5 status.

**NOT VERIFIED:** current reopening tests, structured HTTP conflict responses, denial auditing including middleware paths, concurrency and transaction races, database constraints and immutable history, frontend runtime and browser workflows. Next.js dependencies are absent and the disposable PostgreSQL environment is unconfirmed. Stage 5 is **INCOMPLETE and NOT ACCEPTED**; Stage 6 remains **FROZEN**; Gate B remains **NOT APPROVED**.


## Current institutional evidence decision status

**Evidence policy is institutionally unresolved.** The institution has not established:

1. Acceptable evidence document or record types, or approved evidence sources.
2. Roles allowed to upload, review or access evidence, including separation-of-duties requirements.
3. Retention periods and start events, legal holds and exceptions.
4. Who may approve evidence deletion and who may execute it.

The existing free-text reference does not establish evidence ownership, authorized access, authenticity or provenance. It is not verified evidence and does not satisfy the supporting-evidence requirement. The presence of a reference does not authorize or approve operational use.

**Evidence-backed allocation corrections and cancellations are NOT READY FOR OPERATIONAL ACCEPTANCE.** The shared allocation change service now rejects both operations after existing authorization and scope checks, before returning a prior result or mutating records. A free-text reference cannot bypass this guard. The guard is unconditional and must remain until an institutionally approved evidence service is implemented and verified. Authored tests and the guard have not been executed. Protected evidence handling, institutional decisions and separately authorized verification remain outstanding.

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

Synthetic emergency-grant tests were authored for duration, expiry, revocation, self-approval, scope parameters and step-up. They use a test-only broad scope validator; they do not verify the confirmed institutional roles or their scopes. Concurrent replacements, end-to-end session reassociation, middleware denial auditing, detailed evidence provenance and the remaining Stage 5 test matrix are unimplemented or unverified. Legacy time and session conversion remains blocked on institutional mapping. No test or migration has been run.
## Earlier Stage 5 blocker review (historical)

Assignment replacement and revocation before opening are authored for supervisors with dedicated permissions, fresh step-up, reason, version and retry key. Open-session changes are blocked by unconfigured emergency approver roles and authoritative scope validator plus missing session-assignment reassociation. The grant service contains 30-minute, expiry, revocation and scope checks, but this path has not been integrated or verified. Closed-session assignment changes are denied by approved policy.

Allocation correction and cancellation are authored before opening and after closure with their respective permissions, evidence reference, version, retry key, snapshots and history. Open-session changes are denied. Supporting evidence is a required reference; its authenticity and protected storage are not yet verified. Denial auditing uses the existing handler-level wrapper and does not yet capture every target and reason or middleware-level denial.

The allocation change service queries the frozen physical_qr relation when it is installed. For isolated Stage 5 database verification, provision an empty independent test database and include the existing physical_qr schema and its migration dependencies; do not load or migrate historical or production data. The schema must be available because silently skipping the relation could allow changes that conflict with an existing mapping. Applying migrations requires separate authorization.

A static defect was corrected so moving to the same seat number in a different room is not treated as an unchanged seat. Allocation audit context now includes before and after fields. No runtime verification was performed. Authored tests cover selected session denial and workbook alias cases, not the complete required test matrix. Existing Stage 5 verification checklist remains pending. Stage 6 remains frozen and Gate B is not approved.



This section describes the current source after the reopening pass. The earlier entries below are preserved as development history and describe the state at the time they were written.

## Implemented in source, verification pending

Room sessions have tenant-scoped opening and closing services. A supervisor with `attendance.session.reopen`, an active membership and recent step-up may reopen a closed session by supplying its ID, current version and a reason. The transaction checks the room, examination, active assignment and overlapping open sessions. Reopening records the actor, timestamp and reason in change history and an audit event. The original closure snapshot on the session remains unchanged. Every subsequent closure is recorded with its own snapshot in change history. Existing closed sessions without a prior closure change record have their existing snapshot archived on reopening, with its historical reason explicitly unavailable.

The room session history is available through the existing history endpoint for users with `allocations.history`. The opening and closing actions also produce audit events. Instance-level history protections do not establish database-level immutability.

Allocation previews use server-side, actor- and tenant-bound records with a 15-minute expiry. Explicit abandonment revokes the preview. Simulation does not create allocation records, but a confirmable preview creates preview metadata and an audit event.

## Earlier policy-gated status (historical)

- Forced assignment replacement remains disabled. Before enabling it, the owner must specify permitted emergency circumstances and the authorized grant-approval workflow within P-01 and P-02. The implementation must check the dedicated permission, fresh step-up, grant revocation and transaction-time scope, session state, mandatory reason and audit evidence.
- Assignment revocation remains disabled. The owner must decide permitted circumstances before a session, during an open session and after closure, and whether ordinary revocation differs from emergency unassignment. Existing checks cover tenant ownership, `invigilators.assign`, step-up, reason, version and a restriction when active allocations exist.
- Allocation correction and cancellation remain disabled. The owner must specify circumstances and authority before session opening, during an open session and after closure. P-05 already requires dedicated permission, reason, evidence, actor/time and immutable history, plus separate authorization for closed-session corrections. Those controls and any downstream attendance impact still need integration before enabling the operations. Existing code checks tenant ownership, `allocations.correct`, step-up, reason and version and contains unreachable preservation logic.
- Session reopening is implemented but no attendance decision or post-close correction workflow is implemented. Closure snapshots contain allocation references and unresolved counts only.
- Legacy workbook rows with date/time or session fields remain rejected. The institution must provide the timezone, interpretation of naive Excel dates, exact mappings between legacy session labels and authoritative examinations, time matching and daylight-saving policy where applicable, and a way to resolve ambiguous examination instances. No default time or session is applied.
- Automatic detection of abandoned previews is not implemented. Explicit abandonment is supported.

## Verification still pending

No migration, test, build, browser, database or concurrency verification has been performed. Verify role and permission enforcement, session locking and races, snapshot preservation over repeated close and reopen cycles, audit denial coverage, preview revocation and confirmation races, workbook parsing and tenant isolation in an isolated environment. Stage 1–4 identity, MFA enrollment, grant configuration, audit database protections, cross-table tenant consistency, uniqueness, retention and export limitations remain open.

# Historical implementation notes
# Stage 5 allocation and room management

Room and invigilator corrections require version, reason, permissions and recent step-up. Active configurations prevent room deactivation. Active assignments prevent profile deactivation. Assignment replacement remains disabled until session lifecycle integration. Revocation is blocked while allocations exist.

Allocation preview validates all proposed rows without creating allocation records. It returns row-level errors and a short-lived signed preview. Confirmation requires the unchanged complete dataset and revalidates under transaction-time authorization. A repeated confirmation key is accepted only for the same actor and dataset. Workbook preview accepts Registration ID, Exam Room ID and Seat columns in XLSX format, with upload and expansion limits and no formulas. IDs are explicit and tenant-scoped.

Corrections retain the prior allocation, create a replacement and record before/after history. Cancellation retains the allocation. A dedicated allocation history permission controls history reads. Model-level history methods do not provide database-level immutability.

The code has not been run. Session lifecycle checks for cancellation and allocation correction are not yet implemented. Forced assignment replacement remains disabled. Workbook compatibility with legacy allocation layouts, automated seating simulation and import-specific audit events remain unfinished. Concurrency, permissions, tenant ownership, CSRF, signed preview, file parser, migrations and UI must be verified in an isolated environment before use.

Stage 1–4 limitations remain open, including credential enrollment, MFA and session verification, emergency grant configuration, audit database protections, cross-table tenancy, registration and Subject constraints, retention and export policy.

## Stage 5 final pass

Automatic simulation selects only the supplied registrations and rooms, validates the proposal using the allocation service and returns a signed preview only when all selected registrations are placed. It does not create allocations. The confirmation path revalidates the complete proposal. Security and concurrency are not runtime verified.

The explicit XLSX format has Registration ID, Exam Room ID and numbered Seat. Source inspection identified Exam Student Allocation and Student_Exam_Configuration sheets, with USN, Subject Code, Room, Bench and Left/Right Seat in the source template. Legacy import requires explicit per-row registration ID, examination-room ID and numbered-seat mappings. It checks the selected USN, Subject, room and examination relationships, and rejects duplicate legacy bench positions. Legacy rows with examination date/time or session values are currently rejected because authoritative conversion and session matching have not been established. Consequently the ordinary source template is not yet fully supported.

Import preview, row failure counts, explicit mapping resolution, confirmation, retry, rejection and explicit abandonment requests generate audit events without workbook contents. Explicit abandonment is currently an audit record only and does not revoke the stateless signed preview. Expiration remains 15 minutes. Automatic abandonment cannot be detected. Import and simulation functionality has not been executed or verified.

No authoritative room attendance session model or closure snapshot exists in this stage. Assignment replacement and revocation, allocation correction and cancellation remain disabled until session lifecycle checks and preservation requirements are implemented. A policy decision is needed on whether pre-session correction is permitted and what authority may correct during an open or closed session. Approved closed-session correction and reopening permissions, reasons and snapshots must be preserved.

All Stage 1–4 security, database, deployment, retention and export limitations remain open.

## Session and revocable preview pass

Room sessions are bound to an exam room and its assigned invigilator. Opening and closing require active tenant membership, dedicated session permission and recent step-up. An invigilator must be the assigned user; an examination supervisor also needs the dedicated operation permission. Opening rejects an existing session and overlapping open sessions for the same physical room. Reopening remains disabled. Closure snapshots preserve allocation IDs, registration IDs and seats. Since attendance decisions are outside this stage, the snapshot labels all allocations unresolved. No attendance status is assigned.

Allocation preview now writes a server-side preview record and audit event. The record binds actor, tenant and dataset digest, expires after 15 minutes, and can be revoked. Confirmation locks the record, rejects revoked, consumed or expired previews, revalidates all rows and marks the preview consumed in the same transaction. An already committed confirmation key returns its existing result to the same actor and dataset. Abandonment revokes the preview. Simulation does not create allocations, but issuance of its confirmable preview now persists preview metadata and audit evidence.

Room and allocation operations are blocked once a room session exists. Assignment replacement, revocation, allocation cancellation and correction remain disabled until approved circumstances and the dedicated session correction workflows are implemented. Reopening requires the approved separate supervisor permission, reason, fresh step-up and preservation of closure snapshots. Those capabilities are not implemented here.

Source inspection confirmed the legacy parser defaults missing session to Morning, missing start time to 09:30 or 14:00 based on session, and a three-hour end time. Those guesses are not authoritative. The standalone academic examination session contains start and end timestamps but no verified mapping from legacy free-text session labels or timezone rules. Rows containing those legacy fields remain rejected until an institution provides authoritative mapping. Explicit row selection alone does not establish the source timezone or session label meaning.

This is authored code only. None of the migrations, session controls, preview revocation, authorization, concurrency, CSRF, workbook parsing or frontend has been executed or verified. Stage 1–4 limitations remain open.

## Approved policy implementation update

The owner approved pre-session supervisor assignment replacement and revocation, open-session emergency-only changes, closed-session prohibition, pre-session administrator allocation changes and separately authorized closed-session allocation changes. Earlier notes describing all these operations as policy-unresolved are historical.

Pre-session assignment replacement and revocation are authored for supervisors with invigilators.assign, attendance.force_invigilator_assignment, recent step-up, reason, version and idempotency key. Open-session assignment changes remain disabled because emergency-grant approver and authoritative scope configuration and session reassociation are not integrated. Closed-session assignment changes are rejected. The grant framework must remain user/tenant/exam/room-scoped, revocable and limited to 30 minutes.

Allocation changes are authored for examination administrators before opening, and correction officers or supervisors after closure with allocations.correct.closed in addition to allocations.correct. They require reason, supporting evidence reference, step-up, version and idempotency key. Open-session changes are rejected. Replacement checks target room, capacity, current registration and eligibility and retains old allocation history. An allocation linked to a physical scan is blocked pending the controlled QR workflow. The closure snapshot is not rewritten.

The capabilities endpoint supplies the UI with the current tenant membership and session-state decision. The server rechecks authorization independently. Existing preview, session and import paths remain unchanged. Legacy timezone and session mapping remain institutionally unresolved.

All of these controls are authored and unverified. Focused test cases cover only a subset of required cases. Full role, permission, grant, concurrency, audit, workbook and browser verification remains pending. Database-level history immutability and evidence provenance remain unresolved. Stage 6 remains frozen.