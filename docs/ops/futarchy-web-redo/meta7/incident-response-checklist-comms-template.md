# T722 — Incident Response Checklist + Communications Template

Date: 2026-02-28 UTC  
Task: T722  
Parent: T602 (META-7)

## Objective

Create a standardized incident response checklist and communication templates for security/compliance incidents, with severity-driven workflow, clear internal/external messaging structure, and explicit post-incident closure requirements.

---

## 1) Scope and incident types

In scope:
- security incidents (credential exposure, auth bypass, suspicious access)
- compliance incidents (policy breach, restricted-flow exposure, disclosure failure)
- blended incidents (security + legal/compliance implications)

Out of scope:
- non-security operational incidents unless compliance impact exists
- product bug triage without security/compliance relevance

---

## 2) Severity-based response workflow

## 2.1 Severity levels

- **Sev-1 (Critical)**
  - active exploitation, broad user impact, or regulatory-critical exposure.

- **Sev-2 (High)**
  - serious exposure or policy failure with meaningful user/compliance risk.

- **Sev-3 (Moderate)**
  - contained incident with limited impact and no active exploitation.

- **Sev-4 (Low)**
  - suspected issue or near miss requiring review and documentation.

## 2.2 Response workflow by phase

Standard phases:
1. **Detect + Acknowledge**
2. **Classify + Scope**
3. **Contain + Mitigate**
4. **Investigate + Eradicate**
5. **Recover + Monitor**
6. **Close + Review**

## 2.3 SLA targets by severity

- Sev-1: acknowledge <= 5 min, first internal update <= 15 min
- Sev-2: acknowledge <= 15 min, first internal update <= 30 min
- Sev-3: acknowledge <= 60 min, first internal update <= 2 h
- Sev-4: business-hours triage and documented disposition

## 2.4 Immediate containment checklist

For Sev-1/Sev-2 at minimum:
- [ ] declare incident and assign incident commander
- [ ] identify affected flows/surfaces and blast radius
- [ ] apply protective controls (kill-switch, access revoke, flow restrictions)
- [ ] preserve evidence snapshot (logs, config state, timeline markers)
- [ ] start comms cadence with timestamped updates

---

## 3) Internal and external communications templates

## 3.1 Internal comms template (incident channel)

Template:
- **Incident ID:**
- **Severity:**
- **Status:** investigating / mitigating / monitoring / resolved
- **Detected at (UTC):**
- **Owner/IC:**
- **Affected systems/flows:**
- **Current impact:**
- **Containment actions in place:**
- **Next update ETA (UTC):**
- **Open questions/needs:**

Cadence:
- Sev-1: every 15 min or significant change
- Sev-2: every 30 min
- Sev-3/4: event-driven or hourly while active

## 3.2 External comms template (status/user notice)

Template:
- **Headline:** concise, factual incident summary
- **What happened:** plain-language description
- **Who is affected:** user segments/regions/flows
- **What we are doing:** mitigation/recovery actions
- **What users should do now:** clear immediate guidance
- **Current status:** active mitigation / monitoring / resolved
- **Next update timing:** specific UTC target

Constraints:
- avoid speculative root-cause claims before confirmation
- avoid legal admissions not approved by counsel
- use consistent terminology with internal severity state

## 3.3 Compliance/legal-specific addendum template

When compliance impact is possible, include:
- jurisdiction(s) potentially impacted
- disclosure obligations status (pending/triggered/not triggered)
- legal/counsel owner
- required regulator/partner notifications and deadlines

---

## 4) Role and ownership model during incident

- **Incident Commander (IC):** overall coordination, severity decisions, timeline control
- **Security Lead:** technical security triage and containment validation
- **Compliance/Legal Lead:** legal obligations and disclosure guidance
- **Domain Owner(s):** product-flow impact and mitigation implementation
- **Communications Owner:** internal/external message quality and cadence
- **Scribe:** timeline and decision log integrity

Ownership rules:
- one explicit IC at all times
- no external publication without communications owner + legal review (for compliance-sensitive cases)
- handoffs must be logged with UTC timestamps

---

## 5) Post-incident review and closure requirements

## 5.1 Closure criteria

Incident cannot be closed until all are true:
- [ ] immediate threat contained and recovery verified
- [ ] affected flows operating within accepted risk envelope
- [ ] internal + external comms obligations fulfilled
- [ ] timeline and action log complete
- [ ] owner-assigned follow-up actions created

## 5.2 Post-incident review checklist

Required review artifacts:
- incident timeline (detection -> resolution)
- confirmed or best-supported root cause
- impact summary (users, data, jurisdictions, duration)
- control failures and contributing factors
- mitigation effectiveness assessment
- preventive actions with owners + due dates

## 5.3 Closure SLA and governance

- Sev-1/Sev-2: formal postmortem within 5 business days
- Sev-3: review summary within 10 business days
- Sev-4: documented disposition in backlog

Review governance:
- unresolved high-risk follow-ups block “fully closed” status
- recurring incident class must reference prior incident IDs and trend analysis

---

## 6) Runbook linkage and operational hygiene

Runbook must link to:
- kill-switch and degraded-mode controls
- secret leak/credential rotation playbook
- legal disclosure escalation policy
- data-plane/indexer incident runbook

Operational hygiene requirements:
- quarterly tabletop drill using this checklist/template
- annual template review with legal/compliance updates
- periodic audit of comms SLA adherence

---

## 7) Acceptance mapping (T722)

- **Severity-based response workflow**
  - Covered in section 2

- **Internal/external comms templates**
  - Covered in section 3

- **Post-incident review and closure requirements**
  - Covered in section 5
