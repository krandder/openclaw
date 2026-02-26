# T639 — Townhall IA + Navigation Tree (townhall.futarchy.ai)

Date: 2026-02-26 UTC  
Parent: T597 (META-2)  
Source plan: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## Objective
Define information architecture and navigation structure for the governance lifecycle surface so users can move clearly across proposal states and related market/FAO actions.

## Design principles
1. Lifecycle-first IA (state transitions are primary structure)
2. Persona-aware entry points (observer, participant, proposer, moderator)
3. Deterministic cross-linking to `markets.futarchy.ai` and `fao.futarchy.ai`
4. No dead-end routes for critical governance tasks

---

## 1) User personas and entry points

## Persona P1 — Observer (anonymous or read-only)
- Goal: understand active proposals and outcomes
- Primary entry points:
  - `townhall.futarchy.ai/`
  - `townhall.futarchy.ai/proposals?state=published|queued|evaluating|settled`
  - deep links from landing (`futarchy.ai`) and market pages

## Persona P2 — Participant (wallet connected voter/trader)
- Goal: evaluate proposal context and take related market action
- Primary entry points:
  - proposal detail pages
  - “related market” deep links from `markets.futarchy.ai`

## Persona P3 — Proposer (draft/publish workflow)
- Goal: create, iterate, and publish proposals with complete metadata
- Primary entry points:
  - `townhall.futarchy.ai/proposals/drafts`
  - `townhall.futarchy.ai/proposals/new`

## Persona P4 — Moderator / Admin
- Goal: maintain proposal quality, resolve disputes, and manage lifecycle transitions
- Primary entry points:
  - `townhall.futarchy.ai/admin/review-queue`
  - `townhall.futarchy.ai/admin/transitions`

---

## 2) Lifecycle coverage model

Required lifecycle states and canonical labels:
1. **draft**
2. **published**
3. **queued**
4. **evaluating**
5. **settled**

State semantics for IA:
- `draft`: private/author-scoped working state
- `published`: publicly visible, pre-queue, open for initial review/discussion
- `queued`: accepted and waiting for evaluation window
- `evaluating`: active evaluation and market-linked decision period
- `settled`: final outcome recorded, read-only with historical links

---

## 3) Top-level navigation tree

```text
Townhall Root (/)
├─ Proposals (/proposals)
│  ├─ All
│  ├─ Drafts
│  ├─ Published
│  ├─ Queued
│  ├─ Evaluating
│  └─ Settled
├─ My Activity (/me)
│  ├─ Following
│  ├─ My Drafts
│  ├─ My Published
│  └─ My Participation
├─ Calendar (/calendar)
│  ├─ Queue Windows
│  ├─ Evaluation Windows
│  └─ Settlement Timeline
├─ Archive (/archive)
│  ├─ Settled Index
│  ├─ By Category
│  └─ By Organization
├─ Insights (/insights)
│  ├─ Governance Metrics
│  └─ Outcome Distribution
└─ Admin (role-gated) (/admin)
   ├─ Review Queue
   ├─ Transition Controls
   ├─ Policy Flags
   └─ Audit Log
```

---

## 4) Proposal detail IA (single-proposal page)

Route: `/proposals/:proposalId`

Sections (ordered):
1. Header (title, org, state badge, time markers)
2. Proposal summary and rationale
3. Lifecycle panel (state history: draft -> published -> queued -> evaluating -> settled)
4. Eligibility + voting/evaluation instructions
5. Linked market panel (**cross-link to markets**) 
6. Treasury/FAO impact panel (**cross-link to fao when applicable**)
7. Discussion / references / attachments
8. Outcome block (visible strongly in settled state)

Contextual side rail:
- State-specific next actions
- Related proposals
- Related markets

---

## 5) State-specific nav behavior and CTAs

## draft
- Primary CTA (author): `Edit Draft`, `Submit for Publish`
- Secondary CTA: `Preview as Public`
- Non-author viewers: no access or masked metadata per policy

## published
- Primary CTA: `Queue Proposal` (if role-permitted) / `Follow`
- Secondary CTA: `Open Related Market`
- Banner: waiting-for-queue context

## queued
- Primary CTA: `View Evaluation Schedule`
- Secondary CTA: `Open Related Market` (pre-eval context)
- Banner: not active yet

## evaluating
- Primary CTA: `Open Related Market` (to `markets.futarchy.ai`)
- Secondary CTA: `View Treasury Context` (to `fao.futarchy.ai` when relevant)
- Banner: active evaluation period with deadline

## settled
- Primary CTA: `View Final Outcome`
- Secondary CTA: `Open Settled Market Snapshot`
- Banner: immutable finalized state

---

## 6) Cross-links to Markets and FAO

## Markets cross-links (required)

From Townhall -> Markets:
- proposal detail `evaluating` state: deep link to canonical market route
- proposal detail `settled` state: deep link to historical market outcome snapshot
- proposals list cards (published/queued/evaluating): “Related market” link when market exists

Link contract (logical):
- `proposalId`
- `marketId` (if resolved)
- `state`
- `source=townhall`

## FAO cross-links (required when treasury/governance impact exists)

From Townhall -> FAO:
- proposal detail impact panel: link to affected treasury/org context
- queued/evaluating/settled pages: display FAO impact badge and destination

Link contract (logical):
- `proposalId`
- `orgId`
- `impactType`
- `source=townhall`

---

## 7) Navigation rules and guardrails

1. Every lifecycle state must be reachable from:
   - top-level `Proposals` nav
   - direct state-filter URL
2. Proposal detail must always expose current state and previous state trail.
3. If related market is unavailable, show explicit unavailable reason (no silent missing CTA).
4. No route should rely on ambiguous query key aliases for state (`state` is canonical).
5. Admin routes are role-gated and not discoverable in public nav.

---

## 8) Journey coverage (entry -> exit)

## Journey J1: Observer to evaluation context
- Entry: `/` or `/proposals?state=published`
- Steps: list -> proposal detail -> lifecycle panel -> related market link
- Exit: `markets.futarchy.ai/...` or return to proposal state list

## Journey J2: Proposer draft to publish
- Entry: `/proposals/drafts`
- Steps: draft detail -> edit -> submit for publish -> state changes to published
- Exit: published proposal detail

## Journey J3: Participant during active evaluation
- Entry: `/proposals?state=evaluating`
- Steps: evaluating list -> proposal detail -> open market -> return to townhall outcome context
- Exit: market action complete or outcome tracking in townhall

## Journey J4: Settlement review and treasury impact
- Entry: `/proposals?state=settled`
- Steps: settled detail -> outcome block -> FAO impact panel
- Exit: `fao.futarchy.ai` context link when impact exists

---

## 9) Route proposal (canonical)

- `/`
- `/proposals`
- `/proposals?state=draft|published|queued|evaluating|settled`
- `/proposals/new`
- `/proposals/drafts`
- `/proposals/:proposalId`
- `/calendar`
- `/archive`
- `/insights`
- `/me`
- `/admin/review-queue` (role-gated)
- `/admin/transitions` (role-gated)
- `/admin/policy-flags` (role-gated)
- `/admin/audit-log` (role-gated)

---

## 10) Acceptance check for T639

- Covers all lifecycle states (draft/published/queued/evaluating/settled): **Yes**
- Includes user personas and entry points: **Yes**
- Cross-links to markets/fao destinations where relevant: **Yes**
