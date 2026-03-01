# T606 — Current Route Map + User Journeys (`app.futarchy.fi`)

Date: 2026-03-01 UTC  
Parent: T595 (META-0)  
Source plan: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## 1) Scope and method

Goal: capture the current route inventory and primary user journeys in both:
- anonymous (wallet disconnected)
- connected wallet states (supported/unsupported network)

Evidence base:
- pages-router extraction from `futarchy-web/src/pages`
- code-level link references in landing/proposal/market components
- route behavior checks for dynamic/static fallbacks and default redirects

---

## 2) Route catalog (current pages-router inventory)

Detected routes (17):
- `/`
- `/ai-assistant`
- `/companies`
- `/fire-the-ceo`
- `/gnosis/milestones`
- `/gnosis/milestones/gnosis-milestone-0`
- `/market`
- `/markets`
- `/markets/[address]`
- `/markets/new`
- `/milestones`
- `/new-design`
- `/new-design/[marketId]`
- `/parallels`
- `/refactor`
- `/rpc-diagnostics`
- `/supabase`

Non-routes currently linked from UI:
- `/company` (linked from landing CTA, route missing)
- `/documentation` (linked from proposal card, route missing)

---

## 3) Stateful variants by route behavior

### 3.1 Global user states for journey modeling

- **S0 — Anonymous** (wallet disconnected)
  - browsing and read routes accessible
  - write/trade actions trigger wallet connect prompt

- **S1 — Connected + supported network**
  - full interactive path (quote/sign/submit where enabled)

- **S2 — Connected + unsupported network**
  - wrong-network state during transaction-intent paths

### 3.2 Route-specific state notes

- `/`
  - S0/S1/S2: entry landing page
  - current primary CTA points to `/company` (missing route)

- `/companies`
  - S0: browse company cards/highlights
  - S1: browse + owner-specific affordances where applicable

- `/milestones?company_id=<id>`
  - S0/S1/S2: proposal/milestone read path
  - missing `company_id` silently defaults to `9` (implicit context switch)
  - hash variants (`#milestone`, `#market`) alter rendered subview

- `/market?...`
  - query-driven market showcase route
  - empty query redirects to default market/proposal id

- `/markets/[address]`
  - S0: read + connect prompts
  - S1: full market interaction
  - S2: wrong-network path on interaction
  - static fallback behavior rejects unknown/unconfigured addresses

- `/new-design` and `/new-design/[marketId]`
  - parallel route family with the same S0/S1/S2 wallet-state transitions

---

## 4) Top user journeys (entry/exit/dead-end)

## Journey A — Anonymous discovery from landing
- **Entry:** `/`
- **Primary intent:** find a market/proposal quickly
- **Observed path:** CTA points to `/company` (missing), breaking primary route
- **Exit points:**
  - intended: `/companies`
  - actual failure: `/company` dead-end
- **Dead-end:** **Yes**

## Journey B — Company browse to milestone/proposal discovery
- **Entry:** `/companies`
- **Flow:** company card -> `/milestones?company_id=<id>`
- **Exit points:**
  - proposal browsing continues
  - transition to market detail links
- **Dead-end:** low at this step; dependent on downstream link quality

## Journey C — Milestones to market intent
- **Entry:** `/milestones?company_id=<id>`
- **Flow:** proposal card -> `/market?...` or `/markets/<address>`
- **Exit points:**
  - valid market detail
  - default redirect behavior if params missing
- **Dead-end:** medium risk due to mixed query conventions and implicit defaults

## Journey D — Direct shared market link
- **Entry:** `/markets/[address]` or `/market?...`
- **Flow:** market read -> connect wallet -> trade intent
- **Exit points:**
  - trade flow continue (S1)
  - wrong-network correction (S2)
  - not-found on unknown static market address
- **Dead-end:** possible for unconfigured addresses

## Journey E — Proposal docs/create branch
- **Entry:** proposal surfaces and CTAs
- **Flow:** links to `/documentation` and `/markets/new`
- **Exit points:**
  - `/markets/new` (valid)
  - `/documentation` (missing route)
- **Dead-end:** **Yes** (`/documentation`)

---

## 5) Known UX friction points (labeled)

- **FRICTION-1 (High): Landing CTA to missing `/company` route**
  - impact: first-touch journey breaks before user reaches product value

- **FRICTION-2 (High): Proposal card link to missing `/documentation` route**
  - impact: users seeking context/docs hit dead-end

- **FRICTION-3 (Medium): Mixed market deep-link query keys (`proposal` vs `proposalId`)**
  - impact: brittle routing behavior and noisy analytics attribution

- **FRICTION-4 (Medium): Silent defaulting behavior (`/milestones`, `/market`)**
  - impact: user intent can be overridden without explanation

- **FRICTION-5 (Medium): Static-only market address handling (`fallback: false`)**
  - impact: valid but not-preconfigured links fail with not-found behavior

---

## 6) Migration implications (for META-0 scope freeze)

- dead-end routes (`/company`, `/documentation`) are MVP blockers for clean journey parity
- deep-link contract must be normalized to one canonical query/param schema
- silent defaulting should become explicit UX with user-visible context
- dynamic market route strategy should support safe unknown-address handling (or explicit graceful fallback)

---

## 7) Acceptance mapping (T606)

- **Route catalog with stateful variants:** sections 2 and 3.
- **Top journeys with entry/exit/dead-ends:** section 4.
- **Known UX friction points clearly labeled:** section 5.
