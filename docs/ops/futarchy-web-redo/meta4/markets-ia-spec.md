# T671 — Markets IA Spec (Lean List/Detail/Positions)

Date: 2026-02-26 UTC  
Parent: T599 (META-4)  
Source: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## Objective
Define a lean information architecture for `markets.futarchy.ai` focused on speed-to-trade across:
- market list
- market detail
- positions view

This spec covers route/state behavior for anonymous and connected users, navigation hierarchy, and explicit links to risk/status surfaces.

---

## 1) IA principles (speed-to-trade)

1. **One decision per screen**: each primary surface should have a single dominant action.
2. **Fast scan -> fast open**: list optimized for sorting/filtering and immediate entry to detail.
3. **Trade path always visible**: buy/sell action visible on detail for connected users.
4. **Risk context never hidden**: risk/status links present in list row and detail header.
5. **Positions continuity**: users can jump from any market to their related position state in one click.

---

## 2) Route map and access state model

## 2.1 Canonical routes

- `/markets` — market list (default landing)
- `/markets/:marketId` — market detail
- `/positions` — user positions portfolio
- `/positions/:positionId` — position detail (optional deep link)

Cross-surface linked routes (explicit):
- `/risk/:marketId` (or risk module anchor on detail)
- `/status/:marketId` (or status module anchor on detail)

## 2.2 Anonymous user state map

Allowed:
- view `/markets`
- view `/markets/:marketId`
- view read-only risk/status summaries

Restricted:
- cannot execute trade actions
- cannot access `/positions` personal portfolio

Anonymous CTAs:
- `Connect wallet/account`
- `View risk details`
- `View market status`

State transitions:
- anonymous -> connect prompt -> connected -> returns to prior route/context

## 2.3 Connected user state map

Allowed:
- full access to `/markets`, `/markets/:marketId`, `/positions`, `/positions/:positionId`
- trade actions on market detail
- watchlist/favorite actions (if enabled)

Connected quick transitions:
- list row -> market detail -> trade panel (primary)
- detail -> positions (filtered by current market)
- positions row -> market detail (same market context)

---

## 3) Navigation hierarchy (lean)

Global nav (top-level):
1. **Markets** (default)
2. **Positions** (connected-only meaningful)
3. **Risk/Status** (direct utility access or dropdown)

Secondary nav inside market detail:
- `Overview` (default)
- `Order/Trade` (connected users)
- `Risk`
- `Status`
- `History`

Hierarchy optimization for speed-to-trade:
- first paint prioritizes list and best-bid/ask probability summary
- detail opens with trade card in viewport for connected users
- mobile keeps sticky primary trade action button

---

## 4) Market list IA

## 4.1 Required list regions

1. Search + filter bar
2. Sort controls
3. Market table/cards
4. Risk/status chips in each row

## 4.2 Required row fields

- market title
- state (`open|paused|settled|closed`)
- key price/probability snapshot
- volume/liquidity summary
- time-to-resolution
- risk chip (severity)
- status chip (data/ops health)
- primary action:
  - anonymous: `View market`
  - connected: `Trade`

## 4.3 List state handling

- loading skeleton
- empty state (with filter reset)
- error state (retry + status link)
- stale-data state (banner + per-row freshness chip)

---

## 5) Market detail IA

## 5.1 Required detail regions

1. Header: title, state, key metrics, risk/status chips
2. Trade panel (primary interaction for connected users)
3. Outcome/price context block
4. Risk disclosure panel
5. Market status/health panel
6. Related links: governance discussion, settlement docs

## 5.2 Anonymous behavior

- trade controls visible but disabled with connect CTA
- all informational modules accessible

## 5.3 Connected behavior

- trade controls enabled (subject to permission/risk checks)
- quick link: `View my position in this market`
- post-trade CTA: `Go to Positions`

---

## 6) Positions IA

## 6.1 Positions list (`/positions`)

Required fields:
- market title/link
- side/outcome
- size
- entry value
- current value / unrealized PnL
- status (`active|closed|settled`)
- risk/status chip inherited from market

Actions:
- `Open market`
- `Adjust position` (route to market detail trade panel)

## 6.2 Position detail (`/positions/:positionId`)

Includes:
- lifecycle timeline (opened/adjusted/closed/settled)
- transaction references
- current risk/status context link to market surfaces

---

## 7) Risk and status surface linkage (explicit)

Required links from each core surface:

From `/markets` row:
- risk quick link -> `/markets/:marketId#risk`
- status quick link -> `/markets/:marketId#status`

From `/markets/:marketId`:
- risk module -> disclosure source + latest risk level
- status module -> data freshness + dependency health + incident reference (if any)

From `/positions`:
- each position includes market risk/status chip linking back to market detail anchors

Link behavior requirements:
- preserve return path (back to prior list/filter state)
- preserve selected market context

---

## 8) Route/state UX matrix (anonymous vs connected)

- `/markets`
  - anonymous: browse, filter, open detail
  - connected: browse, filter, one-click trade entry

- `/markets/:marketId`
  - anonymous: read-only with connect CTA
  - connected: interactive trade + quick jump to positions

- `/positions`
  - anonymous: gated with connect/auth prompt
  - connected: portfolio overview

- `/positions/:positionId`
  - anonymous: gated
  - connected: full position timeline/detail

---

## 9) Performance + speed-to-trade targets

- market list first meaningful render p95 <= 1.5s
- detail open from list click p95 <= 800ms
- trade panel interactive p95 <= 500ms after detail load (connected)
- positions page load p95 <= 1.2s

No route should hide risk/status chips due to lazy-load failures; fallback placeholder must show and link to status diagnostics.

---

## 10) Analytics and audit checkpoints

Track:
- list -> detail click-through rate
- detail -> trade initiation latency
- detail -> positions jump usage
- risk/status link open rate
- anonymous connect CTA conversion from detail

Audit expectations:
- log when trade action blocked by risk/status conditions
- include route context and market id in block events

---

## 11) Acceptance mapping (T671)

- **Route/state map for anonymous + connected users**
  - Covered in sections 2 and 8

- **Navigation hierarchy optimized for speed-to-trade**
  - Covered in sections 1 and 3

- **Explicit links to risk and status surfaces**
  - Covered in section 7
