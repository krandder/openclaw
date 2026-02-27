# T631 — Shared Auth/Session Model for Protected Admin Surfaces

Date: 2026-02-27 UTC  
Parent: T596 (META-1)  
Source plan: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## Objective
Define one shared auth/session model for protected operational/admin surfaces with explicit:
- role and capability boundaries
- token/session lifecycle (issue, renew, expire, revoke)
- cross-surface access controls and threat mitigations

Applies to protected routes in:
- `futarchy.ai` admin content controls
- `townhall.futarchy.ai` moderation/ops controls
- `fao.futarchy.ai` treasury/ops controls
- `markets.futarchy.ai` market-admin/ops controls
- `apps/admin-ops` (if enabled)

---

## 1) Identity and trust boundaries

## 1.1 Identity source
- Primary: organization IdP with MFA and conditional access.
- Optional step-up factor: wallet proof-of-control for chain-impacting actions.

## 1.2 Token model
- Access token (short-lived): bearer token for API authorization.
- Refresh token (rotating): device-bound, revocable, secure httpOnly storage.
- Session ledger (server-side): authoritative record of session state and revocation chain.

## 1.3 Authorization model
- RBAC baseline with capability scopes.
- Optional ABAC constraints (environment/surface/sensitivity).
- Deny-by-default for all protected routes/actions.

---

## 2) Role/capability matrix

Capability namespaces:
- `read:*` — read system state
- `operate:*` — routine operational actions
- `config:*` — feature/config modifications
- `release:*` — deploy/cutover/rollback actions
- `security:*` — auth policy and role management
- `breakglass:*` — emergency privileged action

| Role | Allowed capability namespaces | Intended use |
|---|---|---|
| `viewer` | `read:*` | Visibility only |
| `operator` | `read:*`, `operate:*` | Routine runbook actions |
| `maintainer` | `read:*`, `operate:*`, `config:*` | Config/flag maintenance |
| `release_manager` | `read:*`, `operate:*`, `release:*` | Controlled production release/rollback |
| `security_admin` | `read:*`, `security:*` | Role grants/revokes, auth policy |
| `super_admin` | all (including `breakglass:*`) | Emergency-only, tightly audited |

Hard separation rules:
1. `security_admin` does not perform routine production release actions.
2. `release_manager` does not manage identity policy/role grants.
3. `super_admin` is break-glass only with mandatory incident record.
4. High-risk actions require step-up auth regardless of role.

---

## 3) Session lifecycle policy

## 3.1 Issuance
Preconditions:
- successful IdP login
- MFA satisfied for privileged roles (`operator+`)
- role claims loaded from central policy store

Session metadata captured:
- subject (`sub`), roles, capability set
- `session_id`, `issued_at`, `expires_at`
- device hash, IP/ASN summary, geo hint

## 3.2 Expiration policy
- Access token TTL: **15 minutes**
- Refresh token absolute TTL: **7 days**
- Idle timeout by role:
  - viewer: 8h
  - operator / maintainer: 4h
  - release_manager / security_admin: 1h
  - super_admin: 30m

## 3.3 Renewal policy
- Refresh tokens rotate on every renewal.
- Previous refresh token is invalid immediately.
- Renewal denied on elevated risk signals:
  - impossible travel
  - major device mismatch
  - policy change/revocation event

## 3.4 Revocation policy
Revocation triggers:
- manual admin revoke
- role downgrade/removal
- compromise suspicion
- repeated policy violations
- break-glass completion timeout

Revocation behavior:
- invalidate active session + descendant refresh chain immediately
- force re-auth for all affected surfaces
- high-risk APIs verify revocation state online (not cache-only)

## 3.5 Step-up policy
Step-up required for:
- deploy/cutover/rollback
- auth policy change
- role grant/revoke
- break-glass actions

Step-up validity window:
- max 5 minutes from successful challenge to action execution

---

## 4) Cross-surface access controls

## 4.1 Shared SSO with strict audience scoping
- Shared issuer allowed across surfaces.
- Token must include explicit per-surface audience (`aud`).
- Token minted for one audience cannot be replayed to another surface API.

## 4.2 Environment segregation
- Distinct scopes per environment (`staging`, `canary`, `prod`).
- Production permissions are explicitly granted, never inferred from non-prod.

## 4.3 Route and action enforcement
- Route guard: coarse access gate.
- API action gate: fine-grained capability check on every mutating call.
- Server-side policy is authoritative; client checks are UX aids only.

## 4.4 Service-to-service boundary
- Internal service calls use workload identity (mTLS/service credentials), not user bearer tokens.
- User intent context propagated as signed delegated claims where required.

---

## 5) Threat considerations and mitigations

1. **Token theft/replay**
   - Mitigations: short access TTL, refresh rotation, jti replay detection, secure cookies.

2. **Cross-surface token confusion**
   - Mitigations: strict `iss/aud/azp` validation and per-surface audience enforcement.

3. **Privilege escalation via stale claims**
   - Mitigations: claim re-check on refresh + high-risk action preflight policy check.

4. **CSRF on admin writes**
   - Mitigations: SameSite policies, CSRF tokens, origin checks for browser mutations.

5. **XSS-assisted privileged action abuse**
   - Mitigations: CSP, output encoding, no token in localStorage, step-up for sensitive actions.

6. **Insider misuse / excessive privilege**
   - Mitigations: least privilege roles, separation of duties, immutable audit logs, dual-control gates.

7. **Session fixation**
   - Mitigations: regenerate session id after login and after privilege changes.

8. **Brute-force and credential stuffing**
   - Mitigations: IdP risk controls, throttling, conditional challenge, anomaly alerting.

---

## 6) Audit and observability requirements

For every privileged mutation, emit:
- `actor_id`
- `session_id`
- `roles` and capability snapshot
- `action`
- `resource`
- `correlation_id`
- `step_up_status`
- source metadata (IP/device hash)

Required alerts:
- repeated step-up failures
- role grant/revoke spikes
- break-glass invocation
- geo/device anomaly spikes
- denied high-risk action spikes

Retention baseline:
- auth/session security logs retained >= 180 days.

---

## 7) Policy defaults and operational guardrails

1. Deny-by-default on protected APIs.
2. No anonymous access to admin surfaces.
3. No long-lived static admin tokens.
4. Break-glass disabled by default and rotated after use.
5. Production release actions require reason code + change reference.
6. Session revocation SLA: propagate revoke globally in <= 60 seconds.

---

## 8) Implementation handoff (META-1)

Monorepo alignment:
- `packages/auth-session`
- `packages/error-taxonomy` (auth/session errors)
- `packages/telemetry` (audit emission)

Implementation artifacts required next:
1. role/capability policy manifest (`roles.yaml` or equivalent policy store schema)
2. session ledger schema with revocation chain and reason fields
3. route/action middleware contract
4. step-up challenge API contract
5. audit event schema + dashboard queries

---

## 9) Acceptance mapping (T631)

- role/capability matrix: **satisfied** (Section 2)
- session expiration/renewal/revocation policy: **satisfied** (Section 3)
- cross-surface access controls + threat considerations: **satisfied** (Sections 4 and 5)
