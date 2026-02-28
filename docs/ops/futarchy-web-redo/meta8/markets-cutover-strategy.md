# T728 — Markets Cutover Strategy (`app.futarchy.fi` -> `markets.futarchy.ai`)

Date: 2026-02-28 UTC  
Task: T728  
Parent: T603 (META-8)

## Objective

Define a low-disruption cutover strategy from `app.futarchy.fi` to `markets.futarchy.ai` using phased traffic migration, explicit health gates, clear abort criteria, and reversible rollback-to-legacy procedures.

---

## 1) Scope and cutover principles

In scope:
- DNS/edge traffic routing from legacy to new domain
- session/auth handoff behavior
- observability and release-control requirements during migration
- rollback safety controls

Principles:
1. gradual migration over big-bang switch,
2. preserve user continuity and wallet/session safety,
3. fail fast on health regressions,
4. maintain immediate rollback path until stabilization window closes.

---

## 2) Phased cutover sequence

## 2.1 Pre-cutover readiness

Required before any traffic shift:
- feature parity checklist signed off for critical paths
- baseline SLOs captured on legacy and new stack
- cross-browser + mobile smoke pass on new domain
- legal/risk disclosure and status links verified
- rollback runbook tested in staging

## 2.2 Phase 0 — dark launch validation

- keep user-facing entry at legacy domain
- run synthetic + shadow checks on `markets.futarchy.ai`
- verify telemetry, alerting, and side-effect guards

Exit criteria:
- no unresolved Sev-1/Sev-2 on new domain
- core path parity metrics within tolerance window

## 2.3 Phase 1 — canary redirect (1–5%)

- route small share of eligible traffic to `markets.futarchy.ai`
- preserve deterministic fallback link to legacy
- monitor latency, error, session continuity, wallet/connect outcomes

Exit criteria:
- health gates pass for >= 60 minutes
- no abort trigger events

## 2.4 Phase 2 — progressive ramp (10% -> 25% -> 50%)

- increase traffic in controlled steps
- require pass window at each step before next increase
- pause progression on any threshold breach

Exit criteria per step:
- p95 latency and error-rate within gate thresholds
- no increase in critical user-impact incidents
- conversion/session KPIs not materially degraded

## 2.5 Phase 3 — primary cutover (100%)

- switch default routing to `markets.futarchy.ai`
- keep legacy path warm in rollback-ready mode
- annotate release event and begin stabilization watch

## 2.6 Phase 4 — post-cutover stabilization

- extended monitoring window (e.g., 24–72h)
- maintain rollback readiness until stability confirmed
- after window, transition legacy to redirect-only or retirement plan

---

## 3) Health gates and abort criteria

## 3.1 Core health gates

At each phase, enforce:
- error rate delta vs baseline <= +1.5 percentage points
- p95 latency delta <= +20% vs baseline
- session handoff success >= 98%
- wallet/connect success not worse than baseline by >2%
- critical path completion rate within acceptable variance

## 3.2 Business/user impact gates

- no significant spike in support incidents tied to cutover
- no increase in stale-data critical warnings attributable to routing
- no compliance/legal warning misfires caused by domain transition

## 3.3 Abort criteria (immediate stop)

Abort and begin rollback when any occurs:
- Sev-1 incident attributable to new domain path
- sustained Sev-2 for >15 minutes without mitigation trend
- critical path failure rate exceeds threshold for 10 minutes
- authentication/session breakage affecting >2% of canary users
- security/compliance control failure in live flow

Abort action:
- freeze progression immediately
- shift traffic back to last known-good phase or full legacy
- open incident and publish status update

---

## 4) Rollback-to-legacy procedure

## 4.1 Rollback prerequisites

Must be pre-configured:
- traffic switch control at edge/load-balancer
- validated legacy service capacity for full traffic
- rollback owner on-call assignment
- rollback communication templates

## 4.2 Rollback steps

1. trigger rollback decision via incident commander/release owner
2. set routing weight back to `app.futarchy.fi` (full or staged)
3. verify new domain no longer receives primary user traffic
4. confirm legacy critical paths healthy
5. keep new domain in observe-only mode for diagnosis
6. publish internal + external status update as required

## 4.3 Rollback verification

- legacy error and latency metrics return to baseline window
- user session/auth success stabilizes
- no unresolved critical incidents remain active
- timeline, trigger, and actions logged for post-incident review

## 4.4 Reattempt policy

Do not reattempt cutover until:
- root cause identified and fix validated
- failed gate metrics demonstrate recovery in controlled test
- reviewer approval for resumed phased rollout

---

## 5) Communications and governance during cutover

Required communication checkpoints:
- pre-cutover go/no-go announcement
- phase progression updates
- abort/rollback notice (if triggered)
- stabilization completion notice

Ownership model:
- release owner: phase progression decisions
- SRE/platform owner: routing and rollback controls
- product/domain owner: user-impact decisioning
- security/compliance owner: policy/control validation

---

## 6) QA checklist

1. verify phased sequence controls and progression criteria
2. verify health gates and alert thresholds are instrumented
3. verify abort criteria trigger rollback workflow correctly
4. verify rollback-to-legacy steps are executable and tested
5. verify communication templates and ownership assignments
6. verify post-cutover stabilization monitoring window

---

## 7) Acceptance mapping (T728)

Literal acceptance strings:
- phased cutover sequence
- health gates and abort criteria
- rollback-to-legacy procedure

- **Phased cutover sequence**
  - Covered in section 2

- **Health gates and abort criteria**
  - Covered in section 3

- **Rollback-to-legacy procedure**
  - Covered in section 4
