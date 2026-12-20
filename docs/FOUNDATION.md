# Identity and security foundation

## Current evidence note

The descriptions below document authored foundation behavior and historical development status, not complete runtime verification or acceptance. The owner has reported isolated historical Stage 5/registry test results; their full logs, identity of the environment and applicability to the current revision have not been independently verified. See `IMPLEMENTATION_COMPLETION_TRACKER.md` for the five reported counts.

Credential enrollment and recovery, authoritative emergency-grant authority/scope configuration, middleware denial auditing, database-level audit protection, concurrency and deployment verification remain outstanding. Evidence policy and emergency authority administration remain institutionally **BLOCKED**. Stage 5 is **INCOMPLETE and NOT ACCEPTED**; Stage 6 remains **FROZEN** and Gate B **NOT APPROVED**. Earlier statements about whether particular tests or migrations had run are historical, not a current independent finding.


## Identity lifecycle

The API uses Django users, password authentication and database-backed Django sessions. POST /api/v1/auth/login requires a username, password and membership ID. The server verifies credentials, active account and active membership, rotates the Django session on login, and creates a revocable AccessSession. The membership ID is a selector only. No tenant or user fallback is used. The session has a fixed 30-minute lifetime as an initial engineering setting. Logout revokes the access session and its grants and clears the Django session. Revoking another session of the same user and tenant requires fresh step-up.

POST /api/v1/auth/csrf is not provided. GET /api/v1/auth/csrf sets the CSRF cookie. Send its value in X-CSRFToken for state-changing requests. Django rotates the CSRF token on login; obtain the new value afterwards. The API uses Ninja SessionAuth and explicit CSRF protection on mutation handlers.

## Authorization boundaries

Protected handlers call resolve_membership. The tenant is bound to the server-side session and revalidated against the active user, tenant, membership and AccessSession. A conflicting X-Tenant-Id is rejected. No fallback is permitted. Operation services call require_permission with an explicit permission and eligible roles. A permission is never inferred from an emergency flag.

Sensitive mutations must use an atomic transaction and lock the current membership and session. The lock path also serializes sensitive operations for a tenant and rechecks the active account. Object-level exam, room, assignment and lifecycle validation is still required in the future business service. The forced-assignment helper requires an atomic transaction and the dedicated permission.

## Step-up

WebAuthn options and verification use a short-lived, single-use database challenge bound to the access session. The verifier requires user verification, the configured RP ID and origin, an enrolled credential belonging to the user, and the stored public key and sign count. Password plus a verified TOTP authenticator is the controlled fallback. TOTP secrets are encrypted using an explicitly configured Fernet key and accepted counters cannot be reused. Successful verification records the method and timestamp on the access session. Privileged checks require a maximum age of 10 minutes. Revocation clears this state. Grant issuance never sets it.

Passkey and TOTP enrollment, recovery and account provisioning are not exposed by this stage. Trusted credential provisioning and verification procedures must be approved before use. No credential or secret is bundled. WebAuthn requires a configured RP ID and origin; TOTP requires an independent encryption key. These integrations have not been executed or verified.

## Emergency grants

Issuance requires a configured approved approver role, the dedicated attendance.emergency_grant.manage permission and fresh step-up. The issuer cannot grant to their own account. A grant is bound to the recipient's active session, tenant, specific operation, exam and room. The recipient must independently hold the required operation permission and eligible role. Grants expire within 30 minutes and no later than the recipient session. Revocation requires a reason, permission and step-up, and is checked under lock during use.

The approver-role configuration is empty by default. An authoritative server-side scope validator is also required before issuance or use. Neither the approver workflow nor the validator is enabled by default. The future exam and room modules must supply the validator and call the grant check inside the protected mutation transaction. Client flags cannot authorize a grant.

## Audit

Required events are inserted in the same database transaction as successful sensitive changes. Handler-level denials are recorded after rollback in a separate transaction. Events include actor, tenant where validated, action, outcome, target, reason and grant reference as applicable. Credentials, OTPs, session cookies and biometric data are excluded. Model-level updates and deletes are rejected, and no audit mutation API is exposed. QuerySet operations and database administrators can bypass model methods. Database-level least-privilege grants, retention and independent audit protection remain deployment requirements. Requests rejected by middleware, Ninja authentication or schema validation may not reach the handler-level denial recorder.

## Configuration and limits

Set ATTENDANCE_WEBAUTHN_RP_ID and ATTENDANCE_WEBAUTHN_ORIGIN to the approved relying party. Set ATTENDANCE_TOTP_ENCRYPTION_KEY through secret management. Configure ATTENDANCE_EMERGENCY_APPROVER_ROLES and ATTENDANCE_SCOPE_VALIDATOR only after policy and scope implementation review. The validator must verify current tenant ownership and exam/room relationships.

Exact retention periods, legal holds, deletion authority and export purposes, fields and recipients remain subject to institutional approval. No unapproved exports or deletion are enabled. No historical data transfer is included. The private-media interface and frontend shell remain as established in Stage 1.

The initial identity migration was handwritten and has not been executed or checked against Django's migration state. Tests, dependency installation, services and database verification require separate authorization.
