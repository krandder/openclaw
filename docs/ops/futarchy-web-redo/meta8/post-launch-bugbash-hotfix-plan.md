# T733 — Post-Launch Bug Bash + Priority Hotfix Window Plan

Date: 2026-02-28 UTC  
Task: T733  
Parent: T603 (META-8)

## Objective

Define a post-launch bug bash process and priority hotfix window protocol that enables rapid issue triage, controlled emergency releases, and clear user/stakeholder communication for known issues.

---

## 1) Scope and operating principles

In scope:
- post-launch validation window after each rollout wave,
- bug intake and triage workflow,
- hotfix approval/release process,
- known-issue communication updates.

Principles:
1. prioritize user-impacting defects first,
2. maintain release safety even under urgency,
3. use severity/SLA policy to prevent queue chaos,
4. communicate early and clearly when issues are known.

---

## 2) Triage SLA and severity policy

## 2.1 Severity definitions

- **S1 Critical**
  - production outage, data integrity risk, security/compliance breach, or blocked critical path.

- **S2 High**
  - major feature degradation with significant user impact and no acceptable workaround.

- **S3 Medium**
  - partial degradation or UX break with workaround available.

- **S4 Low**
  - minor defect/cosmetic issue with low operational impact.

## 2.2 Triage SLA targets

- S1: acknowledge <= 5 min, triage owner assigned <= 10 min
- S2: acknowledge <= 15 min, triage owner assigned <= 30 min
- S3: acknowledge <= 4 h, triage owner assigned <= 1 business day
- S4: acknowledge <= 1 business day, triage owner assigned <= 3 business days

## 2.3 Bug bash intake checklist

Each bug report must include:
- summary and impact statement,
- affected surface/path,
- repro steps and expected vs actual,
- environment (browser/device/version),
- severity proposal,
- evidence (screenshots/logs/error IDs).

Incomplete reports are tagged `needs-info` and do not enter hotfix queue until minimum data is present.

## 2.4 Priority scoring

Hotfix priority considers:
- severity level,
- affected user volume,
- financial/governance/safety risk,
- workaround availability,
- legal/compliance implications.

---

## 3) Hotfix approval and release path

## 3.1 Hotfix window protocol

Post-launch hotfix window (default):
- active for first 72 hours after wave launch,
- extended if unresolved S1/S2 issues remain.

During active window:
- dedicated on-call rotation for triage + fix verification,
- reduced scope for non-essential feature changes,
- expedited release path for approved hotfixes.

## 3.2 Approval path by severity

- **S1**
  - required approvers: engineering owner + SRE/on-call lead + security/compliance owner (if relevant)
  - can use emergency release lane.

- **S2**
  - required approvers: engineering owner + product owner
  - SRE approval required when infra/ops impact exists.

- **S3/S4**
  - normal patch cycle unless explicitly promoted.

## 3.3 Hotfix release steps

1. prepare minimal-scope fix branch
2. run targeted tests + critical smoke suite
3. verify no new known-breaking behavior introduced
4. deploy to canary subset
5. monitor defined success metrics window
6. promote to full production if gates pass

## 3.4 Release safety gates

Must pass before full promotion:
- no regression in critical path completion,
- error rate and latency within guardrails,
- issue-specific verification test passes,
- rollback plan validated and ready.

## 3.5 Rollback rules

Rollback immediately if:
- fix introduces S1/S2 regression,
- key guardrails breached for >10 min,
- user-impact worsens relative to baseline.

Rollback execution:
- revert to last known-good build,
- publish internal incident update,
- reassess fix under controlled validation.

---

## 4) Communication process for known issues

## 4.1 Internal communication cadence

- S1: updates every 15 min until stabilized
- S2: updates every 30 min
- S3/S4: event-driven or daily summary

Internal update template fields:
- issue ID/severity,
- current status,
- impact scope,
- mitigation/workaround,
- ETA or next checkpoint,
- owner and escalation state.

## 4.2 External communication policy

When user impact is meaningful:
- publish known-issue note in status/release channel,
- include workaround (if available),
- provide next update time in UTC,
- update when fixed and verified.

Constraints:
- avoid speculative root cause before confirmation,
- keep language factual and action-oriented,
- align severity language with internal state where possible.

## 4.3 Known issues register

Maintain a live register containing:
- issue ID and title,
- severity and affected personas/flows,
- workaround status,
- fix ETA/target release,
- communication status (internal/external),
- closure timestamp.

---

## 5) Roles and escalation model

Roles:
- triage commander (bug bash lead)
- engineering fix owner
- QA verifier
- SRE/on-call release operator
- communications owner
- security/compliance reviewer (as needed)

Escalation triggers:
- SLA miss on S1/S2 triage,
- repeated failed hotfix attempts,
- conflicting severity assessment,
- legal/compliance impact detected.

Escalation path:
- triage commander -> reviewer/incident governance -> executive decision if release risk unresolved.

---

## 6) Post-window review

At hotfix window close:
- summarize all S1/S2 incidents and outcomes,
- capture top defect patterns,
- document process improvements,
- update runbooks and release checklists.

Required output:
- post-window report with MTTA/MTTR, hotfix success rate, rollback count, and unresolved issues backlog.

---

## 7) Acceptance mapping (T733)

Literal acceptance strings:
- triage SLA and severity policy
- hotfix approval/release path
- communication process for known issues

- **Triage SLA and severity policy**
  - Covered in section 2

- **Hotfix approval/release path**
  - Covered in section 3

- **Communication process for known issues**
  - Covered in section 4
