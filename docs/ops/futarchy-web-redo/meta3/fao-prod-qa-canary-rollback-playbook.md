# T670 — FAO Production QA + Canary Release + Rollback Playbook

Date: 2026-02-26 UTC  
Parent: T598 (META-3)

## Objective
Define a production launch playbook for FAO that provides:
- pre-launch QA gate checklist with explicit pass/fail criteria
- staged canary rollout strategy with monitoring gates
- explicit rollback procedure with owner responsibilities

Primary surface:
- `fao.futarchy.ai`

Related dependencies:
- `townhall.futarchy.ai`
- `markets.futarchy.ai`
- indexer/data pipelines
- notification and incident routing stack

---

## 1) Launch governance model

Roles:
- **Release Manager (RM)** — overall go/no-go owner
- **QA Lead** — test evidence owner
- **SRE/Platform** — deployment + rollback executor
- **Data/Indexer Owner** — freshness/integrity gate owner
- **Product/Governance Owner** — business acceptance owner
- **Security/Compliance Owner** — security and legal-risk gate owner

Decision policy:
- launch requires unanimous PASS on all P0 gates
- P1 warnings may proceed only with RM + Product signoff and documented mitigation
- any P0 FAIL => launch blocked or rollback initiated

---

## 2) Production QA launch gate checklist

Status values:
- `PASS`
- `FAIL`
- `WAIVED` (requires approver + reason + expiry)

## 2.1 P0 hard gates (must pass)

1. **Build/Artifact Integrity**
- Criteria:
  - signed artifact hash matches approved release manifest
  - SBOM generated and attached
- Pass: both true
- Fail: mismatch or missing artifact attestations

2. **Critical Path Functional QA**
- Criteria:
  - treasury panel load, drill-down, freshness chips
  - activity feed pagination + ordering sanity
  - risk disclosure banner trigger/render paths
- Pass: 100% critical-path tests pass in prod-like env
- Fail: any critical scenario fail

3. **Data Freshness SLO Precheck**
- Criteria:
  - registry lag p95 <= 60s; hard max <= 180s
  - candles lag p95 <= 90s; hard max <= 240s
- Pass: all metrics within gate window for 30m pre-launch
- Fail: threshold breach

4. **Error Budget/Availability Gate**
- Criteria:
  - app/API error rate within SLO budget
  - no active Sev-1/Sev-2 incident affecting FAO
- Pass: within budget + no blocking incidents
- Fail: budget exhausted or active blocking incident

5. **Security/Secrets Gate**
- Criteria:
  - no critical unmitigated vulnerabilities in release scope
  - secrets/config validation clean
- Pass: security signoff complete
- Fail: unresolved critical security issue

6. **Rollback Readiness Gate**
- Criteria:
  - tested rollback command path in staging/canary
  - previous stable artifact available and verifiable
  - owner on-call confirmed
- Pass: all true
- Fail: any missing rollback precondition

## 2.2 P1 soft gates (warn/mitigate)

- non-critical UI polish defects
- minor localization gaps with fallback
- low-impact analytics lag

P1 handling:
- can proceed with mitigation ticket + owner + ETA

---

## 3) Canary rollout strategy

## 3.1 Traffic phasing

Recommended sequence:
1. **Phase 0 (dark/verification):** 0% user traffic, internal synthetic checks only (15 min)
2. **Phase 1:** 5% eligible traffic (30 min)
3. **Phase 2:** 25% eligible traffic (45–60 min)
4. **Phase 3:** 50% eligible traffic (60 min)
5. **Phase 4:** 100% traffic after final gate pass

Eligibility controls:
- deterministic user bucketing by stable hash
- keep privileged operator cohort in canary early for observability
- exclude known high-risk tenant/org if pre-approved exception exists

## 3.2 Monitoring gates per phase

Each phase requires gate pass before expansion:

Gate A — Reliability
- error rate delta canary vs baseline <= +0.5%
- p95 latency delta <= +15%

Gate B — Data quality
- freshness stale ratio <= 2% of active cards
- no unresolved critical discrepancy events

Gate C — Functional integrity
- no critical-path regression alarms
- no ordering consistency violations in activity feed

Gate D — Governance/risk correctness
- risk/disclosure triggers fire for seeded canary checks
- change-log linkage success = 100% for sampled disclosures

If any gate fails:
- freeze progression
- investigate for max 15 min
- if unresolved -> rollback to prior stable

---

## 4) Launch-day execution runbook

## 4.1 Pre-launch (T-60 to T-0)

1. Confirm release manifest + commit/artifact IDs
2. Confirm on-call roster and escalation channels
3. Run P0 checklist and capture evidence links
4. Open release tracking incident/ticket (informational)
5. Announce canary start window

## 4.2 Launch execution (T+0 onward)

1. Deploy canary artifact
2. Run Phase 0 synthetic checks
3. Progress through phases per section 3
4. Record gate outcomes each phase
5. Declare full rollout or initiate rollback

## 4.3 Post-launch validation (T+120)

1. Verify steady-state SLOs and freshness
2. Confirm no unresolved critical alerts
3. Publish release outcome summary
4. Close informational release incident if stable

---

## 5) Rollback triggers

Immediate rollback (no waiting window) if:
- Sev-1 incident attributable to release
- sustained critical data discrepancy in treasury metrics
- broken governance risk disclosure linkage for critical events
- authentication/session integrity failure
- legal/compliance blocker discovered post-deploy

Conditional rollback (max 15 min investigation):
- sustained p95 latency breach > 20%
- stale ratio > 5% for >10 min
- critical-path functional regression reproducible in canary/prod

---

## 6) Explicit rollback procedure

## 6.1 Technical steps

1. **Declare rollback**
- RM or SRE can declare under trigger policy
- create/update incident with severity + reason code

2. **Freeze rollout**
- stop phase progression / disable additional traffic to canary

3. **Shift traffic to last stable version**
- route 100% traffic to prior stable deployment target
- verify routing convergence (all nodes/regions)

4. **Revert config toggles**
- restore prior feature flags and risk-control parameters
- validate effective config checksum

5. **Data safety checks**
- verify indexers and state processors aligned with stable schema
- run post-rollback consistency checks for treasury metrics and disclosures

6. **Validation gates after rollback**
- error rate and latency return within baseline envelope
- freshness and discrepancy indicators return to expected state

7. **Communicate and document**
- send rollback notice to operators and stakeholders
- record timeline, impact, and immediate remediation owner

## 6.2 Rollback reason codes

- `RB_REL_CRITICAL_REGRESSION`
- `RB_DATA_INTEGRITY_FAILURE`
- `RB_DISCLOSURE_AUDIT_BREAK`
- `RB_AUTH_SECURITY_FAILURE`
- `RB_COMPLIANCE_BLOCKER`
- `RB_SLO_BREACH_PERSISTENT`

---

## 7) Owner matrix (RACI-style)

| Activity | RM | QA Lead | SRE/Platform | Data/Indexer | Product/Gov | Security/Compliance |
|---|---|---|---|---|---|---|
| Pre-launch gate signoff | A | R | C | C | C | C |
| Canary progression decision | A | C | R | C | C | I |
| Monitoring gate evaluation | C | C | R | R | C | I |
| Rollback declaration | A | I | R | C | C | C |
| Rollback execution | I | I | R | C | I | I |
| Post-incident summary | A | C | C | C | R | C |

Legend: `R` responsible, `A` accountable, `C` consulted, `I` informed.

---

## 8) Evidence and documentation requirements

For every launch attempt, store:
- release manifest (artifact hash, commit, config version)
- completed gate checklist with PASS/FAIL/WAIVED status
- phase-by-phase canary metrics snapshots
- decision log (progress/hold/rollback with rationale)
- incident links (if any)
- post-launch or rollback report

Retention:
- launch records retained >= 180 days online
- rollback incidents retained per incident policy (critical immutable)

---

## 9) Success criteria and exit conditions

Launch success (green):
- all P0 gates pass
- canary phases complete without rollback trigger
- steady-state metrics stable for 2h post-100%

Launch partial success (yellow):
- launch completed with approved P1 waivers
- mitigations tracked with owner/ETA

Launch failure (red):
- rollback executed or launch blocked due to P0 fail

---

## 10) Acceptance mapping (T670)

- **Launch gate checklist + pass/fail criteria**
  - Covered in section 2

- **Canary traffic strategy and monitoring gates**
  - Covered in section 3

- **Explicit rollback procedure and owner matrix**
  - Covered in sections 6 and 7
