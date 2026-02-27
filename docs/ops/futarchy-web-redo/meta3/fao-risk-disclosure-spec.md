# T665 — FAO Risk Banners + Parameter-Change Disclosure Module Spec

Date: 2026-02-26 UTC  
Parent: T598 (META-3)

## Objective
Design a risk/disclosure module for FAO surfaces that communicates parameter-change risk clearly and verifiably.

This module must provide:
- deterministic trigger conditions for banners/disclosures
- a severity taxonomy with copy framework
- auditable linkage from each disclosure to underlying change-log records

Primary surface:
- `fao.futarchy.ai`

Related surfaces:
- `townhall.futarchy.ai` (governance decisions authoring/approval)
- `markets.futarchy.ai` (market-impacting parameter effects)

---

## 1) Scope and user goals

Primary users:
- treasury operator
- governance moderator/admin
- auditor (read-only)
- participant/end user (consumer of risk disclosures)

User goals:
1. quickly understand if a recent or pending change alters risk posture
2. distinguish informational updates from action-required risk
3. inspect provenance: what changed, who approved it, when, and why
4. access immutable historical disclosures for audit and accountability

---

## 2) Parameter domains in scope

All disclosure triggers must map to one or more parameter domains:
- treasury policy limits (allocation caps, reserve floors)
- fee model parameters (basis points, split rules)
- market risk controls (position limits, collateral thresholds)
- settlement/timeout controls (evaluation windows, dispute windows)
- governance execution controls (quorum thresholds, delay/timelock)
- emergency controls (pause switches, guarded mode thresholds)

Each parameter must have:
- `paramKey` (canonical identifier)
- `domain`
- `ownerRole`
- `normalRange`
- `criticalRange`
- `changeControlPolicyRef`

---

## 3) Trigger conditions for banners/disclosures

A disclosure event is emitted whenever any in-scope parameter experiences one of the following:

## 3.1 Trigger classes

1. **Applied change trigger**
- parameter value changed in effective configuration/state

2. **Scheduled/pending change trigger**
- approved change has not yet taken effect but will within policy window

3. **Reverted/rolled-back change trigger**
- parameter reverted to prior value due to incident or governance action

4. **Out-of-band/emergency trigger**
- change executed under emergency path or admin override

5. **Policy-breach trigger**
- effective value enters warning/critical range even without fresh change event

## 3.2 Trigger thresholds

For numeric parameters:
- absolute delta threshold: configurable per `paramKey`
- relative delta threshold: configurable per `paramKey` (e.g., >10%)

Triggering logic:
- disclosure required if either absolute or relative threshold crossed
- disclosure required even for smaller deltas when change class is emergency/override

## 3.3 Cooldown and re-trigger

- same `paramKey` + same effective value cannot re-trigger within 15 min unless severity increases
- pending->applied transition always produces a new disclosure event

---

## 4) Severity taxonomy

Severity levels:
- `info` — contextual update; no immediate action expected
- `warning` — meaningful risk posture shift; review recommended
- `critical` — high-impact/urgent risk; immediate operator attention required

## 4.1 Severity assignment rules

Severity determined by maximum of:
1. parameter risk class (`normal|elevated|critical`)
2. delta magnitude class (`small|medium|large`)
3. execution path risk (`standard|override|emergency`)
4. dependency health context (`healthy|degraded|stale`)

Minimum severity floors:
- emergency/override change => at least `warning`
- critical-range entry => `critical`
- policy-breach sustained >5 min => escalate to `critical`

---

## 5) Banner and disclosure copy framework

Copy must be template-driven and localization-ready.

## 5.1 Required copy components

Every banner/disclosure includes:
- **Headline**: what changed + severity signal
- **Impact summary**: plain-language user/operator effect
- **Scope**: affected modules/surfaces
- **When**: effective timestamp and disclosure timestamp
- **Action guidance**: recommended next step
- **Audit link**: immutable change-log reference

## 5.2 Tone and content rules

- concise and action-first
- no raw backend exception text
- no legal overclaims; use approved legal/risk phrasing keys
- explicitly label uncertainty where source data is degraded/stale

## 5.3 Template keys (minimum)

- `{paramDisplayName}`
- `{oldValue}`
- `{newValue}`
- `{changePercent}` (optional)
- `{effectiveAt}`
- `{approvedBy}`
- `{riskImpactSummary}`
- `{auditRef}`
- `{incidentRef}` (optional)

---

## 6) Banner behavior by severity

## 6.1 Info
- placement: contextual module banner or feed item
- dismissible by user
- remains in history/log regardless of dismissal

## 6.2 Warning
- placement: top-of-panel banner + contextual cards
- dismissible with acknowledgement (tracked)
- reminder resurfacing every 24h while condition remains active

## 6.3 Critical
- placement: sticky top banner + modal-once per session for privileged roles
- cannot be permanently dismissed while active
- requires explicit acknowledgement for operators/admins
- optional action controls: "View diagnostics", "Open incident", "View change log"

---

## 7) Auditable change-log linkage (mandatory)

Each disclosure must link to an immutable change-log entry containing:
- `changeId` (stable ID)
- `paramKey`
- `oldValue`
- `newValue`
- `requestedBy`
- `approvedBy`
- `approvalPolicyRef`
- `executionPath` (`standard|override|emergency`)
- `effectiveAtUtc`
- `recordedAtUtc`
- `reasonCode`
- `rationaleText`
- `ticketOrProposalRef`
- `incidentRef` (nullable)
- `correlationId`

Linkage contract:
- disclosure payload includes `changeId` and `auditRef`
- clicking disclosure must resolve to exact change-log record
- if linkage missing, disclosure severity auto-upgrades to `warning` with reason `RD_AUDIT_LINK_MISSING`

---

## 8) Data model and API contract

Disclosure object (minimum):
- `disclosureId`
- `severity`
- `status` (`active|resolved|superseded`)
- `triggerClass`
- `paramKey`
- `domain`
- `headline`
- `impactSummary`
- `oldValue`
- `newValue`
- `effectiveAtUtc`
- `disclosedAtUtc`
- `sourceFreshnessState`
- `changeId`
- `auditRef`
- `incidentRef` (nullable)
- `expiresAtUtc` (nullable)

Feed/list ordering:
1. active critical first
2. then active warning
3. then active info
4. then resolved/superseded by `disclosedAtUtc` desc

---

## 9) Escalation and lifecycle transitions

Disclosure lifecycle:
- `active` -> `resolved`
- `active` -> `superseded`
- `resolved` cannot return to active (new disclosure must be created)

Escalation rules:
1. warning unchanged >48h => re-notify operators
2. repeated warnings for same `paramKey` (>=3 in 24h) => escalate to critical review
3. critical unresolved >30m => mandatory incident linkage

---

## 10) User preference model

- end users may opt out of info disclosures
- warning may be digestible for non-privileged users
- privileged-role critical disclosures are mandatory and cannot be fully opted out
- all opt-out/digest settings apply only to delivery channel, not in-app audit visibility

---

## 11) Stale-data handling in disclosures

If source freshness is degraded/stale:
- append freshness chip to banner (`data delayed` / `data stale`)
- include last source update timestamp
- if disclosure severity depends on stale source, add qualifier text
- stale > hard threshold triggers companion warning disclosure `RD_SOURCE_STALE`

---

## 12) Observability and audit requirements

Must log:
- disclosure emission event
- disclosure updates (resolved/superseded)
- user/operator acknowledgements
- failed change-log linkage attempts
- severity escalations

Required audit fields:
- `eventId`
- `timestampUtc`
- `actorId` (system/user)
- `disclosureId`
- `changeId`
- `action`
- `oldSeverity` (nullable)
- `newSeverity` (nullable)
- `reasonCode`
- `correlationId`

Retention:
- 180 days online minimum
- immutable append-only record for critical disclosures and emergency changes

---

## 13) Acceptance mapping (T665)

- **Trigger conditions for banners/disclosures**
  - Covered in section 3

- **Severity taxonomy and copy framework**
  - Covered in sections 4, 5, and 6

- **Auditable change-log linkage**
  - Covered in section 7
