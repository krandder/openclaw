# WEBREDO-M1-11 — Shared Auth/Session Model for Protected Admin Surfaces

Date: 2026-03-01  
Task: T631  
Parent: T596 (META-1)  
Source plan: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## Objective

Define one shared auth/session model for protected operational/admin surfaces across Futarchy web apps, with explicit:

- role and capability boundaries,
- token/session lifecycle (issue, renew, expire, revoke),
- cross-surface access controls and threat mitigations.

In-scope protected surfaces:

- `futarchy.ai` (admin content + routing controls)
- `townhall.futarchy.ai` (governance moderation/ops)
- `fao.futarchy.ai` (treasury/ops)
- `markets.futarchy.ai` (market-admin/ops)
- shared internal admin tools (`apps/admin-ops`, if enabled)

---

## 1) Shared security model (what is trusted)

## 1.1 Principals

- **Human admin users**: authenticated via centralized IdP with MFA.
- **Service workloads**: authenticated via workload identity (not human bearer tokens).
- **Emergency operators**: temporary break-glass principals with stronger controls.

## 1.2 Core model

- **Authentication**: centralized SSO (single issuer) with conditional access.
- **Authorization**: RBAC + capability scopes; deny-by-default.
- **Session authority**: server-side session ledger is source of truth for revocation and token family state.
- **Step-up auth**: required for high-risk operations (release/security/break-glass paths).

## 1.3 Non-negotiable defaults

1. No anonymous access to protected admin routes.
2. No long-lived static admin API tokens for interactive surfaces.
3. Client-side role checks are UX hints only; server-side checks are authoritative.
4. Production permissions are explicitly granted (never implied by staging access).

---

## 2) Role/capability matrix

Capability namespaces:

- `read:*` — read operational/admin state
- `operate:*` — routine operational actions (retry, pause/resume safe ops, moderation actions)
- `config:*` — feature/config changes
- `release:*` — deploy/cutover/rollback operations
- `security:*` — identity policy, role grants/revokes, auth controls
- `breakglass:*` — emergency-only privileged actions

### 2.1 Role → capability boundaries

| Role | Allowed capability namespaces | Explicitly not allowed |
|---|---|---|
| `viewer` | `read:*` | all mutating namespaces |
| `operator` | `read:*`, `operate:*` | `config:*`, `release:*`, `security:*`, `breakglass:*` |
| `maintainer` | `read:*`, `operate:*`, `config:*` | `release:*`, `security:*`, `breakglass:*` |
| `release_manager` | `read:*`, `operate:*`, `release:*` | `security:*`, `breakglass:*` |
| `security_admin` | `read:*`, `security:*` | `release:*` (except emergency policy lockdown) |
| `super_admin` | all namespaces incl. `breakglass:*` | n/a (use is exceptional and audited) |

### 2.2 Separation-of-duties rules

1. `release_manager` cannot grant/revoke roles or auth policy.
2. `security_admin` cannot run normal release/cutover workflows.
3. `super_admin` is break-glass only; requires incident reference and post-incident credential rotation.
4. Any role can only act in environments/surfaces explicitly granted by policy.

### 2.3 Cross-surface capability gating

| Surface | Baseline admin capability requirement | Additional high-risk gate |
|---|---|---|
| `futarchy.ai` admin routes | `config:*` or `operate:*` depending endpoint | step-up for publish/routing changes |
| `townhall` moderation/ops | `operate:*` | step-up for irreversible governance interventions |
| `fao` treasury ops | `operate:*` + specific action scopes | step-up + optional wallet proof for treasury-impacting writes |
| `markets` admin ops | `operate:*`/`config:*` | step-up for market state overrides or emergency controls |
| `admin-ops` shared console | role-specific, deny-by-default per module | mandatory step-up for `release:*`, `security:*`, `breakglass:*` |

---

## 3) Token and session lifecycle policy

## 3.1 Token/session artifacts

- **Access token (JWT/OIDC)**
  - short-lived bearer token for API calls
  - contains `sub`, `sid`, `role/capabilities`, `aud`, `env`, `jti`
- **Refresh token (rotating)**
  - opaque or JWT, httpOnly + secure cookie (or equivalent secure storage)
  - one-time use; each refresh rotates token and token-family pointer
- **Session ledger record (server-side)**
  - canonical session state: active/revoked/expired, risk markers, last activity
  - stores refresh token family lineage for chain revocation

## 3.2 Issuance policy

Session issuance requires:

1. successful IdP authentication,
2. MFA completion for all privileged roles (`operator+`),
3. policy lookup for role + capability + environment/surface grants,
4. creation of ledger entry with `session_id`, `issued_at`, `expires_at`, device/network fingerprint summary.

## 3.3 Expiration policy

- Access token TTL: **15 minutes**
- Refresh token idle TTL: **12 hours**
- Refresh token absolute TTL: **7 days**
- Session idle timeout (web session):
  - `viewer`: 8h
  - `operator` / `maintainer`: 4h
  - `release_manager` / `security_admin`: 1h
  - `super_admin`: 30m

Effective session lifetime is the strictest applicable policy among role timeout, refresh idle TTL, and refresh absolute TTL.

## 3.4 Renewal policy

- Refresh rotates on every successful renewal.
- Previous refresh token is invalidated immediately (single-use).
- Renewal denied when risk posture changes, including:
  - impossible travel / impossible device transition,
  - policy/role change since last issuance,
  - session flagged as suspicious by risk engine,
  - revoked token-family ancestor.

## 3.5 Revocation policy

Revocation triggers:

- explicit admin revoke,
- role downgrade/removal,
- compromise suspicion,
- repeated policy violations,
- end of break-glass window.

Revocation effects:

1. mark session + refresh family as revoked in ledger,
2. deny further refresh and privileged API calls,
3. force re-auth across all affected surfaces,
4. propagate revocation globally with target SLA **<= 60 seconds**.

For high-risk APIs (`release:*`, `security:*`, `breakglass:*`), revocation must be checked against online session state (not cache-only).

## 3.6 Step-up authentication policy

Step-up is mandatory for:

- deploy/cutover/rollback actions,
- role grant/revoke and auth policy changes,
- treasury-impacting administrative writes,
- break-glass operations.

Step-up assertion validity window: **5 minutes max** and single-action scoped where possible.

---

## 4) Cross-surface access control model

## 4.1 Audience and issuer controls

- One shared issuer (`iss`) for admin SSO.
- Distinct audience per surface/API (`aud`).
- Tokens minted for surface A are rejected by surface B APIs.
- `azp`/client binding required to prevent token replay between clients.

## 4.2 Environment isolation

- Capability grants are environment-scoped (`staging`, `canary`, `prod`).
- `prod` scopes are separately assigned and audited.
- Non-prod credentials/tokens cannot be promoted into prod trust paths.

## 4.3 Route-level and action-level enforcement

- **Route guard**: coarse authentication + role gate.
- **Action guard**: per-endpoint capability check on every mutating call.
- **Resource guard** (where needed): object-level checks (e.g., proposal/market/treasury domain constraints).

## 4.4 Service-to-service boundary

- Backend services use workload identities (mTLS/service credentials), not user browser tokens for internal calls.
- If user intent must propagate, pass signed delegated claims with narrow scope and short TTL.

---

## 5) Threat considerations and mitigations

| Threat | Risk | Required mitigations |
|---|---|---|
| Token theft/replay | unauthorized admin actions | short access TTL, rotating refresh, `jti` replay detection, secure cookie storage, rapid revoke |
| Cross-surface token confusion | privilege bleed between apps | strict `iss`/`aud`/`azp` validation, surface-specific API audiences |
| Stale privilege claims | ex-user retains access | role/policy re-check on refresh and preflight for high-risk actions |
| CSRF on admin mutations | forged writes from browser | SameSite strategy + anti-CSRF token + origin checks |
| XSS-assisted session abuse | action hijack in admin UI | CSP, output encoding, no token in `localStorage`, step-up for sensitive writes |
| Insider overreach | abuse of broad privileges | least privilege, separation of duties, dual-control for critical actions, immutable audit |
| Session fixation | attacker-controlled session id reuse | rotate session IDs on login and privilege changes |
| Brute-force / credential stuffing | account takeover | IdP risk detection, throttling, adaptive challenge, lockout/alerting |

---

## 6) Audit, observability, and operational controls

Every privileged mutation must emit auditable events with:

- `actor_id`, `session_id`, `role_set`, capability snapshot,
- `surface`, `environment`, `action`, `resource`,
- `correlation_id`, `step_up_status`, source metadata,
- `decision` (`allow`/`deny`) and reason code.

Mandatory alerts:

- repeated step-up failures,
- abnormal role grant/revoke spikes,
- break-glass invocation,
- geo/device anomaly spikes,
- denied high-risk action spikes.

Retention baseline: auth/session security logs retained for **>= 180 days**.

---

## 7) Implementation contracts for META-1

Shared artifacts to implement next:

1. `packages/auth-session` with middleware + policy evaluators.
2. policy manifest/schema (roles, capabilities, environment/surface grants).
3. session ledger schema with token-family revocation chain and reason fields.
4. step-up challenge verification contract.
5. audit event schema + dashboard queries (shared telemetry package integration).

---

## 8) Acceptance mapping (T631)

- **Role/capability matrix**: satisfied in Section 2 (role boundaries + SoD + cross-surface gating).
- **Session expiration/renewal/revocation policy**: satisfied in Section 3.
- **Cross-surface access controls and threat considerations**: satisfied in Sections 4 and 5.
