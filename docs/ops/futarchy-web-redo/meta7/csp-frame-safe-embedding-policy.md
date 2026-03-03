# WEBREDO-M7-05 — CSP / frame-ancestor / Safe embedding policy

Date: 2026-03-03  
Task: T717  
Parent: T602 (META-7)  
Status: Execution-ready

## Objective

Define consistent security header policy across WEBREDO surfaces, including CSP and framing controls, while preserving required Safe embedding compatibility and a controlled report-only to enforce rollout.

---

## 1) Scope

In scope:
- per-surface header policy matrix,
- compatibility notes for Safe embedding,
- report-only to enforce rollout sequence and guardrails.

Out of scope:
- reverse-proxy vendor implementation details,
- browser extension-specific runtime overrides.

---

## 2) Per-surface header policy matrix (required)

### 2.1 Policy baseline directives

Default baseline (tight by default):
- `Content-Security-Policy` with explicit `default-src 'self'`,
- `frame-ancestors` explicitly set per surface,
- `object-src 'none'`, `base-uri 'self'`, `form-action 'self'`,
- script/style directives with nonce/hash strategy where needed,
- explicit `connect-src` allowlist per environment,
- `upgrade-insecure-requests` where mixed content risk exists.

No wildcard sources unless documented exception approved.

### 2.2 Surface matrix

Surface A — Public app shell (non-embedded pages):
- CSP posture: strict self + required API/CDN allowlist,
- `frame-ancestors 'none'` (not embeddable),
- disallow unsafe inline/eval unless nonce/hash backed.

Surface B — Safe-embedded module/pages:
- CSP posture: strict allowlist with Safe-required origins only,
- `frame-ancestors` includes approved Safe parent origins,
- additional restrictions on navigation and form targets.

Surface C — Admin/internal tools:
- CSP posture: strictest + internal endpoint allowlist,
- `frame-ancestors 'none'` unless explicit business exception,
- report endpoint mandatory in both report-only and enforce.

Surface D — Static/docs/help pages:
- CSP posture: minimal functional set with no privileged connects,
- `frame-ancestors 'none'` by default,
- disallow script execution where not needed.

### 2.3 Header precedence and inheritance rules

Rules:
- surface-specific policy overrides global defaults only for explicitly listed directives,
- absent directive falls back to secure global default,
- no implicit environment-specific widening in production.

### 2.4 Environment policy partitioning

Environment-specific allowlists must be isolated:
- dev/staging may include diagnostic origins,
- production allowlist must be minimal and audited,
- promotion requires policy diff review and approval.

### 2.5 Validation requirements

Each deployed surface must provide verifiable headers:
- response-header snapshot test,
- policy parser validation (no invalid directives),
- blocked-source simulation tests for known disallowed cases.

---

## 3) Compatibility notes (Safe embedding) (required)

### 3.1 Approved Safe parent origins

Maintain explicit allowlist for Safe embedding parents:
- canonical Safe app origins by environment,
- no broad wildcard parent origins,
- versioned allowlist updates with review trail.

### 3.2 frame-ancestors compatibility policy

For Safe-compatible surfaces:
- `frame-ancestors` must include only approved Safe origins + self where required,
- non-Safe surfaces must not inherit Safe frame permissions,
- cross-surface leakage of embedding permissions is prohibited.

Fail-closed embed rule:
- if parent origin cannot be resolved or does not exactly match approved allowlist entry, embedding must be denied (no runtime wildcard fallback).

### 3.3 CSP compatibility constraints

Safe embedding compatibility must preserve security:
- permit only required `connect-src`/`script-src` origins for Safe flow,
- keep `object-src 'none'` and restrictive defaults intact,
- avoid blanket `*`/`data:`/`blob:` allowances unless narrowly justified.

### 3.4 Functional compatibility tests

Required tests for Safe surfaces:
- load in approved Safe parent (success),
- load in non-approved parent (blocked),
- transaction flow UI works with enforced CSP,
- no console CSP violations for expected paths.

### 3.5 Known limitations and operator notes

Document expected edge behavior:
- browser-specific frame policy variance,
- staging vs production Safe domains,
- mitigation path for temporary Safe-origin migration.

---

## 4) Report-only -> enforce rollout path (required)

### 4.1 Rollout phases

Phase 1 — Observe (`Content-Security-Policy-Report-Only`):
- deploy candidate policy in report-only,
- collect violation telemetry with sampling controls,
- classify noise vs real breakage.

Phase 2 — Harden:
- remove unnecessary allowances,
- fix application/resource issues surfaced by reports,
- freeze policy candidate for canary.

Phase 3 — Enforce (`Content-Security-Policy`):
- enable enforce on canary cohort/surface,
- monitor error budgets and key user flows,
- expand gradually to full rollout.

### 4.2 Promotion criteria per phase

Promotion requires:
- no critical functional regressions,
- violation rate under predefined threshold,
- Safe embedding compatibility tests passing,
- explicit reviewer/security approval.

### 4.3 Rollback criteria

Rollback to report-only (or previous known-good policy) when:
- critical user journey blocked,
- violation spikes indicate misconfiguration,
- Safe embed flow fails for approved parent origins.

Rollback action must be auditable and time-bounded.

### 4.4 Telemetry and reporting requirements

Capture and retain:
- violation counts by directive/source/surface,
- top blocked origins and affected routes,
- policy version and deployment window,
- enforce vs report-only mode state.

### 4.5 Governance and change control

Policy changes require:
- change request with risk assessment,
- before/after policy diff,
- security review sign-off,
- post-deploy verification evidence.

---

## 5) QA checklist

Must verify:
- per-surface matrix is explicit and non-ambiguous,
- Safe embedding works only for approved parents,
- report-only telemetry is actionable before enforce,
- rollback path is tested and documented.

---

## 6) Acceptance mapping

This spec satisfies T717 acceptance by defining:

- **Per-surface header policy matrix**: surface-specific CSP/frame-ancestor requirements, precedence rules, environment partitioning, and validation steps.
- **Compatibility notes (Safe embedding)**: approved Safe origins, frame-ancestor constraints, CSP compatibility boundaries, and functional tests.
- **Report-only -> enforce rollout path**: phased rollout plan, promotion/rollback criteria, telemetry requirements, and governance controls.
