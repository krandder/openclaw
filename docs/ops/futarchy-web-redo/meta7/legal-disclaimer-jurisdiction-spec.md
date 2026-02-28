# T721 — Legal Disclaimer + Jurisdiction Warning Spec

Date: 2026-02-28 UTC  
Task: T721  
Parent: T602 (META-7)

## Objective

Define legal disclaimer and jurisdictional warning requirements by user flow so regulated-risk messaging is visible, consistent, and enforceable across landing, Townhall, FAO, and Markets surfaces.

---

## 1) Scope and policy intent

In scope:
- user-facing legal disclaimers in pre-action and in-flow contexts,
- jurisdiction-aware warnings and eligibility constraints,
- governance process for unresolved legal questions and counsel review.

Policy intent:
1. prevent misleading expectations (no guarantees/financial advice implication),
2. provide jurisdiction-relevant warnings before high-risk actions,
3. ensure unresolved legal questions are tracked and resolved explicitly.

---

## 2) Disclaimer placement map by surface

## 2.1 Placement tiers

- **Tier A (always-visible concise notice)**
  - short legal/risk line visible near key conversion controls.

- **Tier B (contextual pre-action warning)**
  - shown before entering sensitive flows (trade, resolution-impacting actions, treasury participation).

- **Tier C (full disclosure destination)**
  - long-form legal text page linked from A/B placements.

## 2.2 Surface map

| Surface | Tier A placement | Tier B trigger point | Tier C link target |
|---|---|---|---|
| Landing (`futarchy.ai`) | trust/risk strip near routing cards | route click to Markets/FAO if jurisdiction-sensitive | legal/risk disclosures page |
| Townhall | proposal creation and governance action areas | before proposal state-transition actions | governance legal disclosure page |
| FAO | treasury/sale action panels | before participation/commit actions | treasury risk + eligibility disclosure page |
| Markets | market detail + trade module area | before first trade submit per session and on jurisdiction change | markets risk/legal disclosure page |
| Resolution/admin surfaces | admin action panel footer | before finalization/override actions | operator legal/compliance runbook |

## 2.3 Placement rules

- Tier A copy must be visible without opening modal on common breakpoints.
- Tier B warning must appear before irreversible or financially sensitive action.
- Tier C links must be explicit (“Read full legal/risk disclosure”) and not buried in generic footer only.

---

## 3) Required warning triggers

## 3.1 Trigger classes

1. **Flow trigger (action-sensitive)**
- entering trade submit, treasury participation, or resolution-finalization paths.

2. **Jurisdiction trigger (location/eligibility-sensitive)**
- user region indicates restricted or conditionally allowed jurisdiction.

3. **State trigger (product/system condition)**
- degraded data accuracy, stale pricing, maintenance-safe mode, or known compliance-impacting incidents.

4. **Profile trigger (account/risk profile)**
- missing required acknowledgements, policy updates pending, or eligibility checks incomplete.

## 3.2 Mandatory warning content elements

Each warning must include:
- what activity is affected,
- legal/risk implication in plain language,
- whether user may proceed,
- required next step (acknowledge/stop/read disclosure),
- link to full disclosure.

## 3.3 Trigger severity levels

- `info`: general reminder, no hard block.
- `warning`: caution with explicit acknowledgement.
- `restricted`: action limited until condition met.
- `blocked`: action not allowed in current jurisdiction/state.

---

## 4) Jurisdiction handling policy

## 4.1 Jurisdiction states

- `allowed`
- `conditional`
- `restricted`
- `unknown`

Behavior:
- `allowed`: show standard disclaimers.
- `conditional`: show additional warnings + acknowledgement requirements.
- `restricted`: block covered actions and show jurisdiction notice.
- `unknown`: apply conservative warning and require clarification path where necessary.

## 4.2 Data source and confidence

- jurisdiction determination may use user-declared profile + technical signals.
- conflicts between sources should default to safer behavior until resolved.
- jurisdiction decision reason codes must be auditable.

## 4.3 Re-check triggers

Re-evaluate jurisdiction state on:
- login/session refresh,
- significant profile updates,
- policy version changes,
- suspicious location/account anomalies.

---

## 5) Unresolved legal questions tracking for counsel

## 5.1 Legal question register requirements

All unresolved legal/compliance questions must be tracked in a counsel register with:
- question ID,
- impacted flow/surface,
- jurisdiction scope,
- risk level,
- owner,
- counsel assignee,
- target decision date,
- interim policy behavior.

## 5.2 Interim behavior rules

Until counsel resolves question:
- use conservative warning level (`warning` or `restricted`),
- avoid silent enablement of high-risk actions,
- include temporary notice if user-facing behavior is materially constrained.

## 5.3 Escalation

Escalate unresolved legal items when:
- due date breached,
- impacted action path is launch-critical,
- regulatory context changes materially.

Escalation path:
- product owner -> legal owner -> reviewer/incident governance if launch blocked.

---

## 6) Governance, review, and change control

- legal disclaimer copy changes require legal/compliance review for affected flows.
- each change must include effective date, impacted jurisdictions, and rollout notes.
- monthly review of warning trigger effectiveness and false-positive/false-block rates.

Required audit fields:
- warning version,
- trigger reason code,
- acknowledgement outcome,
- jurisdiction state at decision time.

---

## 7) QA checklist

1. verify disclaimer placement by surface matches map
2. verify warning triggers fire at required action points
3. verify restricted/blocked states prevent prohibited actions
4. verify full disclosure links are present and accessible
5. verify unresolved legal questions are tracked with owner + due date
6. verify acknowledgement and trigger logs capture required audit fields

---

## 8) Acceptance mapping (T721)

- **Disclaimer placement map by surface**
  - Covered in section 2

- **Required warning triggers**
  - Covered in section 3

- **Unresolved legal questions tracked for counsel**
  - Covered in section 5
