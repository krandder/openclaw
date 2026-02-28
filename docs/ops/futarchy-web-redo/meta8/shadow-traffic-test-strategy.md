# T726 — Shadow Traffic Test Strategy

Date: 2026-02-28 UTC  
Task: T726  
Parent: T603 (META-8)

## Objective

Define a shadow traffic testing strategy for applicable Futarchy services that improves release confidence while preventing user-impacting side effects, preserving data privacy, and enforcing explicit rollback criteria.

---

## 1) Scope and principles

In scope:
- backend read and decision services where production request mirroring is feasible,
- pre-release validation for new versions of critical services,
- observability and control-plane requirements for safe shadow runs.

Out of scope:
- direct mirroring of write/transaction-submitting paths without strict suppression,
- shadowing that can modify user-visible or on-chain state.

Principles:
1. zero side effects from shadow execution,
2. privacy-preserving mirrored payload handling,
3. measurable success/failure gates,
4. rapid rollback/disable switch always available.

---

## 2) Eligibility criteria for shadowing

## 2.1 Service eligibility requirements

A service is eligible for shadow testing only if all are true:
- deterministic request handling can be compared against primary results,
- mirrored path can be hard-isolated from production write effects,
- telemetry supports side-by-side outcome analysis,
- runtime can disable shadowing instantly via config/flag.

## 2.2 Flow eligibility classes

- **Eligible by default**
  - read-only query paths,
  - recommendation/ranking inference paths (no user-side writes),
  - pre-computation/validation paths with isolated output sinks.

- **Conditionally eligible**
  - write-adjacent paths (e.g., quote/preflight) if shadow worker is write-suppressed and external calls are mocked/sandboxed.

- **Not eligible**
  - direct transaction broadcast,
  - irreversible state-change endpoints,
  - paths with third-party side effects that cannot be safely stubbed.

## 2.3 Prerequisite checklist

Before enabling shadowing:
- [ ] comparison schema defined (primary vs shadow result fields)
- [ ] side-effect suppression controls verified
- [ ] privacy redaction/tokenization configured
- [ ] dashboards and alert thresholds configured
- [ ] rollback/disable switch tested

---

## 3) Data privacy and side-effect prevention controls

## 3.1 Privacy controls

Required controls for mirrored payloads:
- minimize payload fields to required comparison set,
- redact/tokenize direct identifiers before shadow dispatch,
- avoid persisting raw sensitive data in shadow logs,
- apply retention limits to shadow artifacts.

Data handling rules:
- no secret/session credential replay into shadow services beyond scoped test tokens,
- no copying of privileged auth material into non-production shadow stores,
- all shadow transport must use encrypted channels.

## 3.2 Side-effect prevention controls

Shadow execution must enforce:
- write suppression mode (`NO_WRITE`) at service layer,
- sandboxed or stubbed external integrations for mutating calls,
- idempotency guard to block accidental writes,
- policy-based deny list for sensitive endpoints.

Hard requirements:
- if suppression control health check fails, shadowing auto-disables,
- shadow outputs must not feed user-facing decisions unless explicitly promoted after validation.

## 3.3 Access and audit controls

- access to shadow payloads/results limited to approved engineering/SRE roles,
- audit trail must capture who enabled/disabled shadow mode,
- compare/report exports must exclude sensitive raw values by default.

---

## 4) Success/failure thresholds and rollback triggers

## 4.1 Success metrics

Core success criteria during shadow run:
- response parity rate >= 99% for defined comparison fields,
- latency delta (shadow vs primary p95) within +15%,
- shadow error rate not exceeding primary by >1 percentage point,
- zero detected side effects in protected domains.

## 4.2 Failure thresholds

Trigger failure state if any occurs:
- parity rate drops below 97% for 10 minutes,
- shadow p95 latency exceeds primary by >30% for 15 minutes,
- shadow error rate exceeds primary by >3 percentage points,
- privacy or side-effect control violation detected once.

## 4.3 Rollback/disable triggers

Immediate disable of shadow traffic when:
- side-effect prevention control fails,
- privacy policy breach is suspected,
- incident commander/security owner requests stop,
- platform stability impact is observed (resource contention, queue saturation).

## 4.4 Rollback procedure

1. flip global shadow-disable flag,
2. verify no new mirrored traffic accepted,
3. confirm shadow workers no longer executing,
4. preserve evidence snapshot for investigation,
5. notify owners and record incident/ticket.

---

## 5) Rollout strategy and governance

## 5.1 Phased rollout

- phase 0: dry-run replay with synthetic/sampled traffic
- phase 1: low-rate mirroring (e.g., 1-5%)
- phase 2: moderate mirroring (e.g., 10-25%)
- phase 3: target steady-state mirroring for confidence window

Progression requires passing success criteria for each phase window.

## 5.2 Ownership

- service owner: comparison logic and remediation actions
- platform/SRE owner: runtime safety and disable controls
- security/privacy owner: data handling compliance
- reviewer (hermes): policy acceptance and release readiness

## 5.3 Exception governance

Any deviation from threshold/control policy requires:
- documented risk assessment,
- approver list,
- expiry date,
- mitigation plan.

---

## 6) QA checklist

1. verify eligibility criteria satisfied for target service/flow
2. verify privacy redaction/tokenization in mirrored payload path
3. verify side-effect suppression with negative tests
4. verify success/failure thresholds are instrumented and alerting works
5. verify rollback trigger path and global disable switch
6. verify audit logs for shadow enable/disable and config changes

---

## 7) Acceptance mapping (T726)

Literal acceptance strings:
- eligibility criteria for shadowing
- data privacy and side-effect prevention controls
- success/failure thresholds and rollback triggers

- **Eligibility criteria for shadowing**
  - Covered in section 2

- **Data privacy and side-effect prevention controls**
  - Covered in section 3

- **Success/failure thresholds and rollback triggers**
  - Covered in section 4
