# T670 — FAO Production QA, Canary Release, and Rollback Playbook

Date: 2026-03-02 UTC  
Parent: T598 (META-3)  
Surface: `fao.futarchy.ai`

## Objective

Provide one operational playbook for FAO launch that defines:
- launch gate checklist with explicit pass/fail criteria,
- canary traffic strategy with monitoring gates and promotion rules,
- explicit rollback procedure with clear owner accountability.

This playbook is written for release-day execution by Product, QA, SRE/Platform, Data/Indexer, and Security/Compliance stakeholders.

---

## 1) Release governance and owner model

### 1.1 Roles

- **Release Manager (RM)**: owns launch decision state (`GO`, `HOLD`, `ROLLBACK`).
- **QA Lead**: owns test evidence quality and gate verdict input.
- **SRE/Platform On-Call**: executes rollout/traffic shift/rollback commands.
- **Data/Indexer Owner**: owns freshness/integrity checks and data discrepancy triage.
- **Product/Governance Owner**: confirms user-facing and policy/risk correctness.
- **Security/Compliance Owner**: signs off on security posture and legal-risk copy controls.

### 1.2 Decision policy

- **Any P0 gate = FAIL => launch blocked or rollback triggered.**
- **P1 issues may proceed only with documented mitigation owner + ETA + RM approval.**
- If sign-off disagreement is unresolved at T-0, default state is **HOLD**.

### 1.3 Launch states

- `GO`: all P0 gates passed.
- `HOLD`: gate failure/ambiguity under investigation.
- `ROLLBACK`: release reversed to last-known-good (LKG) artifact.

---

## 2) Production QA launch gate checklist (pass/fail)

Status values:
- `PASS`
- `FAIL`
- `WAIVED` (requires approver, risk note, and expiry timestamp)

### 2.1 P0 hard gates (must pass)

1) **Artifact integrity and deploy readiness**  
Owner: SRE/Platform  
Pass criteria:
- target artifact digest matches approved release manifest,
- deploy config checksum matches approved config bundle,
- LKG artifact digest and deploy path are validated.
Fail criteria:
- digest/config mismatch,
- missing LKG fallback artifact,
- unverified runtime config.

2) **Critical-path functional QA**  
Owner: QA Lead (consult Product/Gov)  
Pass criteria:
- treasury panel critical flows pass (load, refresh state, disclosure visibility),
- activity feed ordering/pagination pass,
- wallet-connect + transaction confirmation path passes in production-like checks,
- zero open Sev-1/Sev-2 functional defects in FAO scope.
Fail criteria:
- any critical path regression,
- Sev-1/Sev-2 defect unresolved at launch cut.

3) **Data freshness and correctness gate**  
Owner: Data/Indexer  
Pass criteria:
- registry lag p95 <= 60s (hard max 180s),
- candles lag p95 <= 90s (hard max 240s),
- discrepancy monitor shows no unresolved critical mismatches for 30m pre-launch.
Fail criteria:
- freshness threshold breach,
- unresolved critical discrepancy,
- inconsistent values across FAO canonical endpoints.

4) **Reliability/error-budget gate**  
Owner: SRE/Platform  
Pass criteria:
- error rate and latency remain within defined SLO envelope during pre-launch window,
- no active Sev-1/Sev-2 incidents impacting FAO dependencies (indexer/RPC/auth/session).
Fail criteria:
- SLO breach,
- blocking incident active.

5) **Security/compliance gate**  
Owner: Security/Compliance  
Pass criteria:
- no unresolved critical vulnerabilities in release scope,
- secret handling checks pass,
- risk/legal copy and disclosure links are present and validated.
Fail criteria:
- unresolved critical security finding,
- missing/incorrect compliance-critical disclosure.

6) **Rollback readiness gate**  
Owner: RM + SRE/Platform  
Pass criteria:
- rollback command path verified in staging/canary rehearsal,
- owner on-call acknowledgements complete,
- rollback comms template pre-populated with channel targets.
Fail criteria:
- rollback path not tested,
- missing owner coverage,
- no communication plan.

### 2.2 P1 soft gates (can proceed with guardrails)

- minor visual/non-critical UX defects,
- low-impact localization fallback gaps,
- non-blocking analytics delays.

Required to proceed with P1s:
- mitigation ticket link,
- named owner,
- ETA,
- RM acceptance in launch log.

---

## 3) Canary traffic strategy and monitoring gates

### 3.1 Traffic phases

Progressive rollout (deterministic user bucketing; no per-request randomness):

- **Phase 0 (dark verify)**: 0% public traffic, synthetic/internal checks only, 15 minutes minimum.
- **Phase 1 (early canary)**: 5% eligible traffic, 30 minutes minimum.
- **Phase 2 (limited ramp)**: 25% eligible traffic, 45 minutes minimum.
- **Phase 3 (broad ramp)**: 50% eligible traffic, 60 minutes minimum.
- **Phase 4 (full)**: 100% traffic only after all gates pass at Phase 3.

Eligibility rules:
- stable hash bucketing by account/session key,
- include internal operator cohort in Phase 1,
- optional explicit exclude list for pre-identified high-risk cohorts.

### 3.2 Gate families evaluated at each phase

Gate family A — **Reliability (SRE owner)**
- canary error-rate delta vs baseline <= +0.5%,
- p95 latency delta vs baseline <= +15%.

Gate family B — **Data integrity/freshness (Data owner)**
- stale-card ratio <= 2%,
- no unresolved critical discrepancy events.

Gate family C — **Functional correctness (QA owner)**
- no critical-path regression alarms,
- transaction confirm/fail ratios within expected envelope.

Gate family D — **Risk/compliance correctness (Product + Security owners)**
- risk disclosure triggers render correctly on sampled flows,
- legal/disclosure links resolve correctly (100% in sampled checks).

### 3.3 Gate decisions

At each phase dwell completion:
- **Promote** when all A/B/C/D gates pass,
- **Hold** when warn-level drift appears without hard breach,
- **Rollback** when hard threshold/critical trigger is hit.

If held:
- max investigation window: 15 minutes,
- unresolved at 15 minutes => rollback to LKG.

### 3.4 Monitoring and logging requirements

Per phase, record in launch log:
- timestamped traffic percentage,
- gate metric snapshot,
- pass/hold/rollback decision,
- decision actor and rationale,
- associated alert/incident links.

---

## 4) Rollback triggers

### 4.1 Immediate rollback triggers (no investigation delay)

- Sev-1 incident attributable to current release,
- critical data integrity failure (material FAO value mismatch),
- broken compliance-critical disclosure path,
- auth/session integrity issue with user impact,
- active security event requiring release withdrawal.

### 4.2 Conditional rollback triggers (investigate up to 15 minutes)

- sustained p95 latency regression > 20%,
- stale data ratio > 5% for >10 minutes,
- reproducible critical-path failure affecting canary cohort.

If unresolved within investigation window: rollback is mandatory.

---

## 5) Explicit rollback procedure (step-by-step)

1) **Declare rollback state**  
Owner: RM or SRE (whichever detects trigger first)  
Action:
- set launch state to `ROLLBACK`,
- open/update incident with reason code,
- notify on-call channel.

2) **Freeze progression**  
Owner: SRE/Platform  
Action:
- stop phase promotions,
- disable additional canary exposure.

3) **Traffic shift to LKG artifact**  
Owner: SRE/Platform  
Action:
- route 100% traffic to LKG deployment target,
- verify all regions/nodes converged to LKG.

4) **Revert release-time config/flags**  
Owner: SRE/Platform (consult Product/Security)  
Action:
- restore pre-release feature flags and runtime config,
- confirm checksum/version match expected LKG config.

5) **Data safety reconciliation**  
Owner: Data/Indexer  
Action:
- verify indexers/processors aligned with stable schema,
- run post-rollback consistency checks on treasury + disclosure data.

6) **Post-rollback validation gates**  
Owners: SRE + QA + Data  
Action:
- verify error/latency return to baseline envelope,
- verify freshness/discrepancy monitors clear,
- verify critical user journeys pass smoke tests.

7) **Communicate and handoff**  
Owner: RM + Product/Gov  
Action:
- issue stakeholder update (impact, current status, next checkpoint),
- assign remediation owner and re-launch criteria.

### 5.1 Rollback reason codes

- `RB_REL_CRITICAL_REGRESSION`
- `RB_DATA_INTEGRITY_FAILURE`
- `RB_DISCLOSURE_COMPLIANCE_FAILURE`
- `RB_AUTH_OR_SESSION_FAILURE`
- `RB_SECURITY_EVENT`
- `RB_PERSISTENT_SLO_BREACH`

---

## 6) Owner matrix (RACI)

| Activity | RM | QA Lead | SRE/Platform | Data/Indexer | Product/Gov | Security/Compliance |
|---|---|---|---|---|---|---|
| Pre-launch P0 gate sign-off consolidation | A | R | C | C | C | C |
| Canary phase promotion decision | A | C | R | C | C | I |
| Monitoring gate evaluation (live) | C | C | R | R | C | C |
| Rollback declaration | A | I | R | C | C | C |
| Rollback execution (traffic/config) | I | I | R | C | I | C |
| Post-rollback validation | C | R | R | R | C | C |
| Launch/rollback comms to stakeholders | A | I | C | I | R | C |

Legend: `R` Responsible, `A` Accountable, `C` Consulted, `I` Informed.

---

## 7) Launch-day checklist (operator view)

### T-60 to T-0 (pre-launch)
- confirm release manifest/artifact/config checksums,
- confirm on-call roster + escalation paths,
- complete P0 checklist with evidence links,
- open launch tracking ticket/incident thread,
- pre-draft success + rollback comms templates.

### T+0 onward (rollout)
- deploy canary artifact,
- execute Phase 0 checks,
- progress phases only on gate pass,
- document every phase decision.

### T+120 (post-full rollout)
- verify 2-hour steady-state metrics,
- confirm no unresolved critical alerts,
- publish launch outcome summary and close tracking thread if stable.

---

## 8) Evidence pack requirements

Every launch attempt must archive:
- artifact digest, commit SHA, runtime config version,
- completed gate checklist (PASS/FAIL/WAIVED),
- per-phase canary metric snapshots,
- decision log entries (promote/hold/rollback),
- incident links and final outcome summary.

Retention:
- launch packets retained >= 180 days,
- rollback incidents retained per incident retention policy.

---

## 9) Acceptance mapping (T670)

- **Launch gate checklist + pass/fail criteria**: Section 2.
- **Canary traffic strategy and monitoring gates**: Section 3.
- **Explicit rollback procedure and owner matrix**: Sections 5 and 6.
