# WEBREDO-M4-01 — Lean IA Spec for Markets / Detail / Positions

Date: 2026-03-02 UTC  
Task: T671  
Parent: T599 (META-4)

## Objective

Define a lean information architecture for `markets.futarchy.ai` that minimizes time from intent -> trade while preserving mandatory risk and system-status visibility.

Primary surfaces:
- Market list
- Market detail
- Positions (portfolio)

---

## 1) IA principles (speed-to-trade first)

1. **Markets is the home screen**: every user lands in a scan-first list.
2. **Single dominant CTA per surface**:
   - list: open/trade market
   - detail: place/adjust trade
   - positions: manage existing exposure
3. **No hidden trust signals**: risk + status are always visible and one click away.
4. **Context continuity**: switching between list/detail/positions preserves market context and return path.
5. **Anonymous users can learn before connecting**: full read-only discovery with clear connect gates only where stateful actions begin.

---

## 2) Canonical route map

### 2.1 Core routes

- `/markets` — default entry; searchable/sortable list of markets
- `/markets/:marketId` — market detail + trade panel + risk/status modules
- `/positions` — connected-user portfolio
- `/positions/:positionId` — connected-user position drilldown

### 2.2 In-page anchors / explicit risk-status surfaces

- `/markets/:marketId#risk`
- `/markets/:marketId#status`

Optional dedicated pages remain compatible (if later introduced):
- `/markets/:marketId/risk`
- `/markets/:marketId/status`

---

## 3) State model by user type

### 3.1 Anonymous user

Allowed:
- browse `/markets`
- open `/markets/:marketId`
- read all informational sections including risk and status

Blocked/gated:
- submit orders/trades
- open `/positions` and `/positions/:positionId`

Connect transition contract:
- Trigger: click on gated action (`Trade`, `Adjust`, `View positions`)
- Flow: connect prompt/modal -> success -> return to exact prior route + scroll/anchor context
- Failure/cancel: remain on current route with no state loss

### 3.2 Connected user

Allowed:
- full use of `/markets`, `/markets/:marketId`, `/positions`, `/positions/:positionId`
- place/adjust/close exposure from market detail
- jump from detail to market-filtered positions view

Required quick paths:
- `/markets` -> `/markets/:marketId` (row click or Trade CTA)
- `/markets/:marketId` -> `/positions?marketId=:marketId`
- `/positions` row -> `/markets/:marketId`

---

## 4) Navigation hierarchy

### 4.1 Global top nav

1. **Markets** (default, always visible)
2. **Positions** (always visible; opens connect gate for anonymous)

### 4.2 Utility nav (persistent)

- `Risk & Disclosures`
- `System Status`

These utility links must be reachable from header/footer on all three primary surfaces.

### 4.3 Market-detail local nav (sticky tabs or section links)

- Overview
- Trade
- Risk
- Status
- Activity/History

Rules:
- Default anchor on entry is `Overview`, but for connected users the Trade module must be in first viewport on standard desktop breakpoints.
- On mobile, persistent bottom CTA (`Trade`) scrolls to Trade section.

---

## 5) Screen-level IA

### 5.1 Market list (`/markets`)

Must include:
- search + filters + sort
- row/card essentials (title, state, probability/price, liquidity/volume, resolution timing)
- row-level risk and status chips
- primary row action:
  - anonymous: `View market`
  - connected: `Trade`

Risk/status linkage requirement per row:
- risk chip -> `/markets/:marketId#risk`
- status chip -> `/markets/:marketId#status`

### 5.2 Market detail (`/markets/:marketId`)

Must include above the fold:
- market identity + state
- key quote/probability summary
- risk chip + status chip
- trade module (interactive if connected, disabled/teaser if anonymous)

Must include in body:
- outcome context and market mechanics
- Risk section (disclosures, constraints, notable hazards)
- Status section (data freshness, dependency health, incidents/degraded mode)
- activity/history

Quick links:
- `View my position` -> `/positions?marketId=:marketId` (connected)
- `Connect to trade` (anonymous, from trade module)

### 5.3 Positions (`/positions` and `/positions/:positionId`)

`/positions` list essentials:
- market title (linked)
- side/outcome
- size/exposure
- entry value and current value
- unrealized/realized PnL
- per-row risk/status chips linking back to market anchors

Actions:
- `Open market` -> `/markets/:marketId`
- `Adjust` -> `/markets/:marketId#trade`

`/positions/:positionId` essentials:
- position lifecycle timeline
- transaction references
- current market status + risk links

---

## 6) Route/state UX matrix

- `/markets`
  - anonymous: discover + filter + open market detail
  - connected: discover + filter + open detail with immediate trade path

- `/markets/:marketId`
  - anonymous: full read, gated trade controls, connect CTA
  - connected: full read + active trade controls + jump to filtered positions

- `/positions`
  - anonymous: connect gate with return-to support
  - connected: portfolio overview and management actions

- `/positions/:positionId`
  - anonymous: connect gate
  - connected: full position drilldown

---

## 7) Risk and status surfacing requirements (explicit)

1. **Always-visible chips** on list rows, detail header, and positions rows.
2. **Dedicated detail sections** (`#risk`, `#status`) must exist on every market detail.
3. **Global utility links** to risk and status resources available from every core route.
4. **Failure-safe behavior**:
   - if risk/status data fetch fails, show degraded placeholders and keep links available
   - never silently hide risk/status entry points

---

## 8) Speed-to-trade constraints

- List meaningful render p95 <= 1.5s
- List click -> detail interactive shell p95 <= 800ms
- Detail -> trade module interactive p95 <= 500ms after shell load (connected)
- Detail -> positions filtered route transition p95 <= 400ms (client-side nav)

Optimization rules:
- prefetch likely detail routes from visible list rows
- preserve list query params (`sort`, `filters`, `cursor`) in back navigation
- avoid modal detours between detail and trade for connected users

---

## 9) Acceptance mapping (T671)

- **Route/state map for anonymous + connected users**
  - Sections 2, 3, and 6 define route availability and state transitions by user type.

- **Navigation hierarchy optimized for speed-to-trade**
  - Sections 1 and 4 define global/local hierarchy and interaction rules minimizing steps to trade.

- **Explicit links to risk and status surfaces**
  - Sections 2.2, 5, and 7 define mandatory risk/status chips, anchors, and utility links across all core surfaces.
