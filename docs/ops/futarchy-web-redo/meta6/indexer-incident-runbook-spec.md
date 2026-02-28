# T712 — On-Call Runbook Spec for Indexer/Data-Plane Incidents

Date: 2026-02-28 UTC  
Task: T712  
Parent: T601 (META-6)

## Objective

Define a practical on-call runbook specification for indexer and data-plane incidents, including incident classification, response playbooks, escalation ownership, and post-incident verification/closure controls.

---

## 1) Scope and on-call goals

In scope:
- indexer pipeline failures and data freshness incidents,
- chain-specific ingestion failures,
- schema/parse failures in data-plane paths,
- stale/inconsistent data impacts on user-facing surfaces.

On-call goals:
1. detect and classify incidents quickly,
2. execute deterministic mitigation steps,
3. escalate to correct owners with clear SLA,
4. verify recovery before closure,
5. capture learnings for recurrence prevention.

---

## 2) Incident classification and response playbooks

## 2.1 Incident classes

Class A — **Availability failure**
- indexer down, ingestion halted, or persistent pipeline crash.

Class B — **Freshness lag/staleness**
- data arrives but lag exceeds thresholds and affects UX decisions.

Class C — **Data correctness mismatch**
- values inconsistent vs source/chain truth, including partial corruption.

Class D — **Performance degradation**
- elevated latency or backlog growth without total outage.

Class E — **Schema/contract failure**
- parse/validation failures due to schema drift or incompatible payloads.

## 2.2 Severity mapping

- **Sev-1**: broad user impact or unsafe decision risk (trade/governance correctness compromised)
- **Sev-2**: major degraded behavior with meaningful user impact
- **Sev-3**: localized or recoverable degradation
- **Sev-4**: low-risk anomaly/no user-facing impact yet

Severity assignment considers:
- affected surfaces,
- correctness risk,
- blast radius (chains/features/users),
- expected time-to-recovery.

## 2.3 Standard response playbook (all classes)

0. **Acknowledge alert**
- ack in on-call channel and incident system.

1. **Classify + severity set**
- choose class (A-E) and severity (Sev-1..4).

2. **Containment action**
- apply safest mitigations first (read-only mode, stale warnings, feature gates).

3. **Diagnose root signal**
- inspect chain-specific dashboards, error classes, backlog, and deploy markers.

4. **Recover service**
- restart/roll-forward/rollback/replay as class-specific playbook dictates.

5. **Verify recovery**
- confirm metrics and data correctness checks return to healthy windows.

6. **Communicate status**
- periodic updates + closure summary.

## 2.4 Class-specific playbooks

### A) Availability failure

Immediate actions:
- failover indexer workers where possible,
- enable degraded/stale warning state on affected surfaces,
- pause risky write actions if data-plane dependency is required for safety.

Recovery actions:
- restart failed workers,
- validate connectivity to chain/RPC + storage dependencies,
- replay missing blocks/events from checkpoint.

### B) Freshness lag/staleness

Immediate actions:
- activate stale-data warning severity based on lag tier,
- reduce non-critical processing load,
- prioritize latest-block ingestion path.

Recovery actions:
- clear backlog bottlenecks,
- scale worker partitions if safe,
- validate lag trend convergence to threshold.

### C) Data correctness mismatch

Immediate actions:
- quarantine affected data domain/chain,
- suppress unsafe actions relying on suspected incorrect data,
- snapshot evidence (expected vs observed values).

Recovery actions:
- identify bad transform or source discrepancy,
- replay corrected transform over affected range,
- run consistency diff before re-exposing data.

### D) Performance degradation

Immediate actions:
- apply load-shedding for non-critical jobs,
- tune queue concurrency and backpressure safeguards,
- inspect hot partitions/chains.

Recovery actions:
- optimize bottleneck path,
- restore normal processing profile gradually,
- validate p95/p99 stabilization.

### E) Schema/contract failure

Immediate actions:
- switch parser path to previous compatible schema version when available,
- isolate failing payload type,
- notify schema owner.

Recovery actions:
- patch compatibility adapter or schema contract,
- rerun failed payload batch,
- verify parse success and downstream integrity.

---

## 3) Escalation ownership matrix

## 3.1 Ownership roles

- **Primary on-call (Data Platform)**
  - first response, incident commander (until handed over), containment.

- **Secondary on-call (Backend/Infra)**
  - dependency failures, scaling, infrastructure remediation.

- **Domain owner (Markets/Townhall/FAO)**
  - user-impact interpretation and feature-level gating decisions.

- **SRE/Incident commander**
  - Sev-1/Sev-2 coordination, external status updates, timeline control.

- **Schema/Data contract owner**
  - required for class E incidents and migration-related failures.

## 3.2 Escalation timelines

- Sev-1: page primary + secondary + incident commander immediately; domain owner within 10 min.
- Sev-2: page primary/secondary immediately; domain owner within 20 min.
- Sev-3: notify primary on-call; escalate if unresolved after 60 min.
- Sev-4: queue for business-hours triage unless trend worsens.

## 3.3 Escalation triggers (automatic)

- unresolved Sev-1 beyond 15 min,
- repeated failed recovery attempts (>2) within 30 min,
- correctness-impacting mismatch touching user actions,
- multi-chain simultaneous degradation.

---

## 4) Post-incident verification and closure checklist

## 4.1 Recovery verification gates

Before incident can move to “resolved”:
1. ingestion resumed and lag below warning threshold for sustained window
2. error rates back within normal baseline for affected chain(s)
3. stale/correctness warnings reduced to expected level
4. spot-check data correctness against source truth
5. temporary mitigations reviewed (kept or rolled back intentionally)

## 4.2 Closure checklist

Required closure artifacts:
- incident timeline with key events and decisions,
- root cause hypothesis/confirmation,
- impact summary (scope + duration),
- mitigation steps applied,
- verification evidence (metrics + checks),
- follow-up actions with owners and due dates.

Closure rules:
- no closure without owner-assigned follow-ups for unresolved systemic gaps,
- Sev-1/Sev-2 require postmortem review entry,
- recurring incidents require linkage to previous incident IDs.

## 4.3 Post-incident communication

- publish concise user-facing summary when user impact occurred,
- update internal runbook notes with any improved steps,
- update alert thresholds/playbooks if signal quality was poor.

---

## 5) Runbook operational requirements

- runbook must be reachable from alert payload and dashboards,
- each playbook step should include command/query references (where available),
- review runbook monthly and after every Sev-1/Sev-2,
- test at least one incident drill per quarter.

---

## 6) Acceptance mapping (T712)

- **Incident classification and response playbooks**
  - Covered in section 2

- **Escalation ownership matrix**
  - Covered in section 3

- **Post-incident verification and closure checklist**
  - Covered in section 4
