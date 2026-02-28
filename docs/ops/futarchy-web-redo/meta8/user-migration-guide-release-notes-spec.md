# T730 — User Migration Guide + Release Notes Spec

Date: 2026-02-28 UTC  
Task: T730  
Parent: T603 (META-8)

## Objective

Define a user migration guide and release-notes framework for rollout waves, with persona-specific instructions, explicit breaking-change disclosure format, and clear support/escalation contact flow.

---

## 1) Scope and communication principles

In scope:
- migration guidance for key user personas across Townhall/FAO/Markets,
- release-notes structure for phased rollout waves,
- support and escalation pathway for migration blockers.

Principles:
1. role-relevant instructions over generic docs,
2. breaking changes must be explicit and actionable,
3. communication synchronized with rollout phases,
4. support path visible at every migration step.

---

## 2) Persona-specific migration instructions

## 2.1 Persona set

1. **Governance Operator (Townhall-focused)**
2. **Treasury Participant (FAO-focused)**
3. **Active Trader (Markets-focused)**
4. **Read-only Observer/Researcher**
5. **Integrator/Power User (tooling/API-aware)**

## 2.2 Instruction template per persona

Each persona section must include:
- what changes for this persona,
- required pre-migration checks,
- first-login/first-action steps,
- validation checklist (“how to confirm you are good”),
- known caveats and where to get help.

## 2.3 Persona migration playbooks (minimum)

### Governance Operator

- confirm saved proposal links redirect correctly
- verify proposal creation/edit permissions in new flow
- check state-transition visibility and alerts
- fallback: link to legacy reference docs if specific feature delayed

### Treasury Participant

- confirm wallet/network requirements before entering FAO
- verify treasury panel and participation controls render correctly
- review updated risk/disclosure notices before action

### Active Trader

- verify domain migration and bookmark updates
- confirm market list/detail and trade preflight behavior
- check quote freshness/status indicators and warning states
- verify post-trade confirmation path and support route

### Observer/Researcher

- confirm navigation changes and new status locations
- verify read-only access to proposals/markets/trust artifacts

### Integrator/Power User

- review endpoint/URL/domain changes and deprecations
- validate auth/session handling changes
- test critical automation scripts against migration checklist

---

## 3) Release-notes framework by rollout wave

## 3.1 Release note sections (required)

1. **Wave summary** (what is changing now)
2. **Who is affected** (persona/region/feature scope)
3. **What users must do** (if any)
4. **Breaking changes** (explicit format; see section 4)
5. **Known issues/workarounds**
6. **Support and escalation contacts**
7. **Next wave preview** (optional but recommended)

## 3.2 Wave publishing cadence

For each wave:
- T-7 days: pre-wave advisory
- T-1 day: final migration reminder
- T0: release notes publication
- T+1 to T+3 days: follow-up updates for known issues/fixes

## 3.3 Versioning and traceability

Each release note entry must include:
- wave ID/version
- published timestamp (UTC)
- owner/editor
- linked rollout ticket(s)
- last updated timestamp when edited

---

## 4) Known-breaking-change disclosure format

## 4.1 Required disclosure schema

Every breaking change block must include:
- **Change ID**
- **What changed** (precise behavioral/interface change)
- **Who is impacted** (persona/surface)
- **Impact severity** (`high|medium|low`)
- **Required user action**
- **Deadline/effective date**
- **Workaround (if available)**
- **Support contact**

## 4.2 Severity guidance

- **High**: blocks core workflow unless user acts
- **Medium**: degrades workflow or requires adjustment
- **Low**: minor adaptation required, non-blocking

## 4.3 Formatting and placement rules

- breaking-change section must appear near top of notes (not buried)
- use concise bullets and plain language
- avoid vague phrases like “minor updates” for impactful changes
- include migration examples for high-impact changes

---

## 5) Support/escalation contact flow

## 5.1 Support channels by tier

Tier 1 (self-help):
- migration FAQ and troubleshooting steps

Tier 2 (support team):
- support inbox/form/chat with incident category tags

Tier 3 (engineering/on-call escalation):
- routed through support for critical migration blockers

Tier 4 (security/compliance/legal escalation):
- used when issue includes account security, jurisdiction, or disclosure risks

## 5.2 Escalation triggers

Escalate immediately when:
- user blocked from critical path after migration
- evidence of data inconsistency/security issue
- breaking change missing or materially inaccurate in notes
- jurisdiction/legal notice conflict discovered

## 5.3 Contact-flow requirements in notes/guides

All user-facing migration docs must include:
- primary support contact method
- expected response window by severity
- emergency escalation instruction for critical account/trading issues
- incident/status page link when active incident exists

---

## 6) Governance and quality controls

- product/content owner approves migration copy accuracy
- domain owners verify persona instructions for their surfaces
- reviewer validates breaking-change completeness and support flow visibility
- updates after publication require changelog delta note

QA checks before publish:
1. persona sections complete and non-contradictory
2. breaking changes follow required schema
3. support contacts tested and reachable
4. links and deadlines validated

---

## 7) Acceptance mapping (T730)

Literal acceptance strings:
- persona-specific migration instructions
- known-breaking-change disclosure format
- support/escalation contact flow

- **Persona-specific migration instructions**
  - Covered in section 2

- **Known-breaking-change disclosure format**
  - Covered in section 4

- **Support/escalation contact flow**
  - Covered in section 5
