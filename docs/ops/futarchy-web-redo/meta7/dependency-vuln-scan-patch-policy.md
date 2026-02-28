# T718 — Dependency Vulnerability Scanning + Patch Policy

Date: 2026-02-28 UTC  
Task: T718  
Parent: T602 (META-7)

## Objective

Define a dependency vulnerability scanning workflow and patch-governance policy that ensures predictable detection, prioritized remediation by severity SLA, controlled exceptions, and safe verification/rollback for patch releases.

---

## 1) Scope and principles

In scope:
- application/runtime dependencies (direct + transitive)
- container/base image dependencies
- build-tooling dependencies
- SBOM generation and vulnerability triage workflow

Principles:
1. continuous visibility of dependency risk
2. severity-driven remediation SLAs
3. explicit, time-bounded risk acceptance
4. verify patch impact before broad rollout
5. rollback readiness for every production patch change

---

## 2) Scan cadence and severity SLAs

## 2.1 Scanning cadence

Required scan schedule:
- **on every PR**: incremental dependency scan + policy gate
- **daily**: full repository + container image scan
- **weekly**: full transitive dependency audit + SBOM refresh
- **on release cut**: release-candidate vulnerability re-scan
- **out-of-band**: emergency scan when new critical CVE advisory appears

Minimum outputs per scan:
- scanner version and timestamp
- package, version, CVE/advisory id
- severity, exploitability metadata (if available)
- affected component path/image

## 2.2 Severity policy

Severity levels:
- `critical`
- `high`
- `medium`
- `low`

Use normalized severity from approved scanner feed; where multiple sources disagree, choose highest severity until triaged.

## 2.3 Remediation SLAs

Default SLA targets:
- **critical**: fix/mitigate within 24h
- **high**: fix/mitigate within 7 days
- **medium**: fix/mitigate within 30 days
- **low**: fix/mitigate within 90 days or next maintenance cycle

SLA start point:
- first confirmed detection timestamp in production-relevant branch.

SLA stop point:
- fix deployed to production, or approved exception active with compensating controls.

## 2.4 Policy gates

Merge/release gates:
- block merge for unresolved critical findings without approved exception
- block release if critical/high findings exceed allowed threshold for release profile
- medium/low may pass with tracked backlog and owner assignment

---

## 3) Exception handling and risk acceptance process

## 3.1 Exception criteria

Exceptions may be requested only when:
- no patched version exists,
- patch causes unacceptable regression risk,
- dependency is not reachable/exploitable in deployed context (must be proven),
- temporary business-critical deadline requires deferment with controls.

## 3.2 Required exception payload

Each exception must include:
- vulnerability identifier(s)
- affected components and environments
- exposure analysis (reachability + exploitability)
- compensating controls
- owner + reviewer approvals
- expiration date (mandatory)
- remediation plan and target date

## 3.3 Approval workflow

- requester: service/dependency owner
- required reviewers: security owner + engineering owner
- critical exceptions: require incident commander or equivalent security authority approval

Rules:
- no exception without expiry
- no auto-renewal; renewal requires fresh review
- expired exceptions are treated as policy violations

## 3.4 Compensating controls examples

- network/access restriction
- feature disablement for vulnerable path
- runtime WAF/policy rule
- stricter input validation or sandboxing
- temporary workload isolation

---

## 4) Patch verification and rollback requirements

## 4.1 Verification requirements

Before production patch rollout:
1. dependency diff review (old -> new versions)
2. vulnerability re-scan confirms finding resolved or reduced
3. unit/integration/regression tests pass
4. smoke test on critical user flows
5. performance and error-rate sanity checks

For high/critical patches, additionally require:
- canary deployment validation
- monitoring watch window with explicit success criteria

## 4.2 Rollout strategy

- stage 1: canary cohort
- stage 2: partial rollout
- stage 3: full rollout

Progression gates:
- no new Sev-1/Sev-2 incidents attributed to patch
- latency/error budgets remain within threshold
- no critical functional regressions in key routes

## 4.3 Rollback requirements

Every patch rollout must define rollback plan:
- previous known-good artifact/version reference
- rollback command/procedure
- rollback decision criteria
- owner accountable for execution

Rollback triggers:
- severe functional regression
- elevated error/latency above guardrails
- security control incompatibility introduced by patch

## 4.4 Post-patch validation

After rollout (or rollback), verify:
- vulnerability status in scanner = remediated/accepted with valid exception
- production health metrics stable
- incident/task logs updated with outcome

---

## 5) Governance, ownership, and reporting

Ownership model:
- security owner: policy stewardship and exception governance
- service owner: remediation execution
- release owner: rollout/rollback control
- reviewer (hermes): acceptance review for policy compliance

Reporting cadence:
- weekly vulnerability posture report (open findings by severity + SLA aging)
- monthly trend report (MTTR, exception volume, repeat vulnerabilities)

Required KPIs:
- SLA compliance rate by severity
- mean time to remediate (MTTR) per severity
- exception count and average age
- repeat vulnerability recurrence rate

---

## 6) QA checklist

1. verify scan cadence executes and results are persisted
2. verify severity SLAs and aging calculations are accurate
3. verify gate behavior for critical/high vulnerabilities
4. verify exception workflow enforces approvals + expiry
5. verify patch verification checklist completion evidence
6. verify rollback procedure tested for high/critical patches
7. verify reporting outputs include SLA and exception posture

---

## 7) Acceptance mapping (T718)

- **Scan cadence and severity SLAs**
  - Covered in section 2

- **Exception handling and risk acceptance process**
  - Covered in section 3

- **Patch verification + rollback requirements**
  - Covered in section 4
