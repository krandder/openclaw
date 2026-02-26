# T631 — Shared Auth/Session Model for Protected Admin Surfaces

Date: 2026-02-26 UTC  
Parent: T596 (META-1)  
Source plan: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## Objective
Define a shared auth/session model for protected operational/admin surfaces across Futarchy Web Redo with explicit:
- role/capability boundaries
- session lifecycle policy (issue, renew, expire, revoke)
- cross-surface access controls and threat mitigations

## Scope
Applies to protected/admin routes in:
- `futarchy.ai` (admin-only content management/ops links)
- `townhall.futarchy.ai` (governance moderation/admin panels)
- `fao.futarchy.ai` (treasury/admin operations)
- `markets.futarchy.ai` (market ops/admin controls)
- shared admin/ops utilities under monorepo (`apps/admin-ops` if enabled)

---

## 1) Identity and trust model

## 1.1 Identity source
- Primary identity: organization-managed user identity provider (IdP) with MFA support.
- Optional wallet binding: for sensitive actions, require wallet proof-of-control as step-up factor.

## 1.2 Token model
- Access token: short-lived JWT (or opaque token with introspection) for API authorization.
- Refresh token: rotating, revocable, device-bound token stored in secure httpOnly cookie (or equivalent secure store for non-browser flows).
- Session record: server-side session ledger keyed by `session_id`, linked to user + role grants + device fingerprint metadata.

## 1.3 Authorization model
- RBAC baseline with scoped capabilities.
- Optional ABAC constraints for environment/surface/action (e.g., prod vs staging).
- Deny-by-default for all admin endpoints.

---

## 2) Role and capability matrix

Capability key:
- `R`: read
- `W`: write/modify
- `A`: approve/release
- `X`: execute sensitive action

Roles:
1. **viewer** — read-only operational visibility
2. **operator** — perform routine operational actions
3. **maintainer** — modify configs/flags/runbooks within approved bounds
4. **release-manager** — approve and execute deploy/cutover/rollback gates
5. **security-admin** — auth policy, role grants, emergency revocation
6. **super-admin** — break-glass role (strictly controlled, audited)

| Capability Domain | viewer | operator | maintainer | release-manager | security-admin | super-admin |
|---|---|---|---|---|---|---|
| Dashboard/health read | R | R | R | R | R | R |
| Incident annotations | - | W | W | W | W | W |
| Retry/requeue routine jobs | - | X | X | X | - | X |
| Feature flag edits | - | - | W | A | - | A |
| Config changes (non-auth) | - | - | W | A | - | A |
| Deploy/cutover trigger | - | - | - | X | - | X |
| Rollback execution | - | - | - | X | - | X |
| Role assignment/revocation | - | - | - | - | X | X |
| Auth policy changes | - | - | - | - | X | X |
| Break-glass emergency ops | - | - | - | - | X (policy) | X (action) |

Policy notes:
- No single role should both modify auth policy and execute unrestricted production writes except controlled `super-admin` break-glass.
- `release-manager` actions in production require step-up auth and reason code.

---

## 3) Session lifecycle policy

## 3.1 Session issuance
- Preconditions:
  - IdP authentication success
  - MFA satisfied for privileged roles (`operator+`)
  - role claims resolved from central policy store
- Session metadata captured:
  - user id
  - role set
  - issued-at
  - device/client fingerprint hash
  - IP/ASN summary

## 3.2 Expiration
- Access token TTL: **15 minutes**
- Refresh token absolute TTL: **7 days**
- Inactivity timeout:
  - viewer: 8h
  - operator/maintainer: 4h
  - release-manager/security-admin: 1h
  - super-admin: 30m

## 3.3 Renewal
- Sliding renewal only via valid rotating refresh token.
- Rotation on every refresh; previous token immediately invalidated.
- Renewal denied on risk triggers (IP country jump, impossible travel, device mismatch above threshold).

## 3.4 Revocation
Revocation triggers:
1. manual admin revocation
2. role downgrade/removal
3. credential compromise suspicion
4. repeated policy violations
5. break-glass session closure

Revocation semantics:
- immediate invalidation of session and all descendant refresh tokens.
- access token denylist/introspection check enforced for high-risk endpoints.

## 3.5 Step-up authentication
Required before sensitive actions:
- deploy/cutover
- rollback
- auth policy changes
- role grants/revokes
- break-glass usage

Step-up methods:
- fresh MFA (<5 min)
- optional wallet signature challenge for chain-impacting actions

---

## 4) Cross-surface access controls

## 4.1 Shared session boundary
- Single sign-on across protected surfaces with shared issuer/audience policy.
- Surface-specific audience claim required (`aud` includes target app/service).
- Tokens minted for one surface cannot be replayed on another without explicit audience binding.

## 4.2 Environment segregation
- Distinct role scopes per environment: `staging`, `canary`, `prod`.
- Production privileges are explicit and never inferred from staging grants.

## 4.3 Capability gating by route/action
- Route guard checks for coarse access.
- Action-level policy check at API boundary for every mutating action.
- Server-authoritative checks; client checks are UX-only.

## 4.4 Service-to-service auth
- Internal admin APIs use workload identity (mTLS/service token), not user tokens.
- User action context passed as signed delegated claims where needed.

---

## 5) Threat considerations and mitigations

1. **Token theft/replay**
- Mitigation: short access TTL, refresh rotation, httpOnly secure cookies, device binding signals, jti replay detection.

2. **Cross-surface token confusion**
- Mitigation: strict `iss/aud/azp` validation + per-surface audience.

3. **Privilege escalation via stale role claims**
- Mitigation: role claims revalidated on refresh and high-risk actions; immediate revocation on role changes.

4. **CSRF on admin mutations**
- Mitigation: same-site strict cookies where possible + CSRF token for browser writes + origin checks.

5. **XSS leading to action abuse**
- Mitigation: CSP, output encoding, no token in localStorage, step-up before sensitive operations.

6. **Insider misuse / excessive privilege**
- Mitigation: least privilege roles, dual-control for release/security actions, immutable audit logs.

7. **Session fixation**
- Mitigation: regenerate session id after auth and privilege change events.

8. **Brute-force/credential stuffing**
- Mitigation: IdP-side risk controls, throttling, CAPTCHA/conditional challenge, anomaly alerts.

---

## 6) Audit and observability requirements

For every privileged action, log:
- actor id
- role set
- session id
- action type
- target resource
- before/after summary (when applicable)
- correlation id
- source IP/device hash
- step-up proof status

Alerting requirements:
- repeated failed step-up attempts
- role grant/revoke activity spikes
- break-glass usage
- cross-geo session anomalies
- denied high-risk action attempts

Retention:
- auth/session security logs retained per policy minimum (recommend >= 180 days for ops/security trails).

---

## 7) Policy defaults and guardrails

1. Deny-by-default on all protected APIs.
2. No anonymous access to admin surfaces.
3. No long-lived static admin tokens.
4. Break-glass credentials disabled by default and rotated after each use.
5. Production release actions require reason code and change ticket reference.

---

## 8) Implementation handoff (META-1)

Monorepo package alignment:
- `packages/auth-session`
- `packages/error-taxonomy` (for auth/session error codes)
- `packages/telemetry` (audit/event emission)

Required artifacts to implement next:
1. role policy manifest (`roles.yaml`/policy store schema)
2. session schema (DB/table with revocation chain)
3. middleware contract for route + action checks
4. step-up challenge API contract
5. audit event schema for privileged actions

---

## 9) Acceptance check for T631

- Role/capability matrix: **Yes** (section 2)
- Session expiration/renewal/revocation policy: **Yes** (section 3)
- Cross-surface access controls + threat considerations: **Yes** (sections 4 and 5)
