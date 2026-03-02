# T726 — Shadow Traffic Test Strategy

Date: 2026-03-02 UTC  
Task: T726  
Parent: T603 (META-8)

## Objective

Define when shadow traffic is applicable for Futarchy Web Redo services, and enforce safety + observability guardrails so mirrored production traffic increases confidence without creating user risk.

---

## 1) Applicability and eligibility criteria

Shadowing is **not** universal. A flow is eligible only when it can be mirrored and analyzed safely.

### 1.1 Eligibility gate (must all be true)

A service/endpoint is eligible only if:
- The request can be replayed to a shadow target without changing user-visible state.
- Shadow execution is isolated from production writes (DB writes, queue publish, external mutation, chain submission).
- Primary vs shadow outcomes can be compared using a defined schema.
- Observability exists for parity, latency, errors, saturation, and safety-control health.
- A tested kill switch can disable shadowing immediately.

If any gate is false, do not shadow.

### 1.2 Flow classification

- **Eligible by default**
  - Read-only APIs
  - Pricing/quote/read-model endpoints with no persistence
  - Validation/inference paths whose outputs are not user-serving

- **Conditionally eligible (explicit sign-off required)**
  - Write-adjacent preflight paths
  - Endpoints calling third parties where mutating calls can be fully stubbed

- **Not eligible**
  - Transaction broadcast/sign/submit paths
  - Endpoints with irreversible state transitions
  - Any flow where side effects cannot be technically prevented and verified

### 1.3 Readiness checklist (pre-enable)

- [ ] Endpoint is classified (eligible/conditional/not eligible) and documented.
- [ ] Comparison contract is defined (fields, tolerances, normalization rules).
- [ ] Side-effect prevention controls are implemented and tested.
- [ ] Privacy controls are implemented and tested.
- [ ] Dashboards + alerts are live.
- [ ] Kill switch tested in staging and production-like environment.

---

## 2) Data privacy and side-effect prevention controls

## 2.1 Privacy controls (mandatory)

- **Data minimization:** mirror only fields required for execution + comparison.
- **Identifier protection:** hash/tokenize direct identifiers before shadow transport where feasible.
- **Sensitive-field policy:** redact secrets, auth artifacts, and high-risk personal fields from logs and comparison exports.
- **Retention limits:** shadow request/response artifacts use short TTL and auto-deletion.
- **Access control:** shadow datasets and dashboards restricted to approved engineering/SRE/security roles.
- **Transport/storage security:** encrypted in transit and encrypted at rest.

## 2.2 Side-effect prevention controls (mandatory)

- **Global no-write mode** in shadow services (`NO_WRITE=true`) enforced at service layer.
- **Mutating integration stubs** for external systems (DB write APIs, webhooks, chain RPC send methods, partner mutating endpoints).
- **Policy deny-list** blocks shadow execution for sensitive endpoint classes.
- **Idempotency + hard fail guards** prevent accidental mutating calls.
- **Output isolation:** shadow outputs are never consumed by user-facing decision paths.

## 2.3 Safety control health checks

Before and during runtime, continuously verify:
- no-write guard active,
- mutation stubs active,
- deny-list loaded,
- output sink isolation active.

Any failed health check => immediate shadow disable + incident creation.

---

## 3) Observability constraints

Shadowing may run only when observability covers the minimum signal set below.

### 3.1 Required metrics

Per endpoint/service and per phase:
- Shadow volume and sampling ratio
- Primary-vs-shadow parity rate
- p50/p95/p99 latency delta
- Error rate delta
- Resource overhead (CPU/memory/queue depth)
- Safety-control health status
- Privacy-control violations count

### 3.2 Required telemetry shape

- Correlation ID linking primary and shadow execution.
- Structured diff reason codes (schema mismatch, tolerance breach, timeout, dependency drift, etc.).
- Audit events for shadow enable/disable and config changes (who/when/why).

### 3.3 Alerting requirements

Real-time alerts must exist for:
- parity degradation,
- latency/error regression,
- safety control failure,
- privacy control violation,
- platform saturation caused by shadow workload.

---

## 4) Success/failure thresholds and rollback triggers

## 4.1 Success thresholds (promote to next phase only if all pass)

Across the evaluation window for a phase:
- Parity rate >= 99.0% on required comparison fields
- Shadow p95 latency <= primary p95 + 15%
- Shadow error rate <= primary error rate + 1.0 percentage point
- Safety/privacy violations = 0
- No material production saturation attributable to shadow load

## 4.2 Failure thresholds (hard fail)

Declare shadow phase failed if any occurs:
- Parity < 97.0% for 10 continuous minutes
- p95 latency delta > +30% for 15 continuous minutes
- Error rate delta > +3.0 percentage points for 10 minutes
- Any confirmed side effect
- Any confirmed privacy policy breach
- Sustained resource contention that threatens production SLOs

## 4.3 Immediate rollback/disable triggers

Trigger immediate disable (no waiting window) when:
- no-write or stub guard fails,
- privacy guard fails,
- side effect is detected or strongly suspected,
- incident commander/SRE/security requests emergency stop.

## 4.4 Rollback procedure

1. Activate global shadow kill switch.
2. Verify ingress stops accepting mirrored traffic.
3. Drain/stop shadow workers.
4. Capture evidence snapshot (metrics, logs, diffs, config hash).
5. Open/attach incident and notify owners.
6. Require explicit sign-off before re-enable.

---

## 5) Rollout policy

- **Phase 0:** synthetic + recorded replay (no live mirroring)
- **Phase 1:** 1–5% mirrored production traffic
- **Phase 2:** 10–25% mirrored traffic
- **Phase 3:** target steady-state shadow window for release confidence

Phase advancement requires passing section 4.1 plus reviewer approval.

---

## 6) Ownership and governance

- **Service owner:** endpoint classification, comparison contract, remediation of mismatches
- **Platform/SRE owner:** runtime isolation, kill switch reliability, saturation controls
- **Security/privacy owner:** privacy controls and retention policy compliance
- **Reviewer (hermes):** acceptance against META-8 policy gates

Exceptions require written risk acceptance with owner, expiry date, and mitigation plan.

---

## 7) Acceptance mapping (T726)

- **Eligibility criteria for shadowing** → Section 1
- **Data privacy and side-effect prevention controls** → Section 2
- **Success/failure thresholds and rollback triggers** → Section 4
