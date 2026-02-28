# WEBREDO-M1-07 — Shared Chart Wrappers + Formatting Utilities Plan

Date: 2026-02-26  
Task: T627  
Parent: T596 (META-1)

## Objective

Design a shared chart wrapper and formatting utility layer that makes Markets, Townhall, and FAO render data with:

- consistent visual/semantic behavior,
- deterministic number/time formatting,
- stable chart axes and anti-jitter behavior under live updates.

---

## 1) Shared package boundaries

Proposed packages:

- `packages/chart-kit`
  - chart adapters and wrappers
  - shared interaction model (hover, zoom, crosshair, tooltip contracts)
  - performance + anti-jitter policies
- `packages/formatting`
  - numeric, token, percent, price, and time formatting
  - locale-aware but deterministic defaults

## 1.1 Chart abstraction boundaries

Inside `chart-kit` (owned by shared platform):

- data contract normalization
  - `CandleSeriesPoint`, `LineSeriesPoint`, `AreaSeriesPoint`, `DepthPoint`
- viewport/axis policies
  - y-domain strategy
  - x-time bucket strategy
- rendering wrappers
  - `PriceChart`, `DepthChart`, `VolumeChart`, `Sparkline`
- state + interaction wrappers
  - crosshair state
  - tooltip model
  - loading/error/empty states
- performance guards
  - update throttling, decimation, memoized transforms

Outside `chart-kit` (app/domain owned):

- business data fetching (subgraph/checkpoint/rpc)
- domain-specific event annotations (proposal milestones, market close markers)
- app-specific layout composition

Rule:
- apps pass normalized datasets + config; wrappers own rendering mechanics.

---

## 2) Chart wrapper API contract

Example wrapper contract (conceptual):

- input:
  - `series[]` (typed normalized data)
  - `timeDomain` (optional fixed/range)
  - `yDomainPolicy` (`fixed|expand-only|windowed`)
  - `stabilityPolicy` (`strict|balanced|responsive`)
  - `displayConfig` (theme/token references)
- output callbacks:
  - `onHover(point|range)`
  - `onZoom(range)`
  - `onViewportChange(viewState)`
  - `onRenderDiagnostics(metrics)`

Chart wrappers should never accept raw provider responses directly.

---

## 3) Numeric formatting standards (shared `formatting`)

## 3.1 Numeric classes

- **price** (e.g., YES price, token quote)
- **percent** (probability, slippage)
- **token amount** (base/quote balances)
- **fiat/display value**
- **compact large values** (K/M/B)

## 3.2 Default precision policy

- price:
  - >= 1000: 2 decimals
  - 1..999.99: 3 decimals
  - < 1: 4–6 significant digits (domain-configurable cap)
- percent/probability:
  - standard UI: 2 decimals (`12.34%`)
  - compact badges: 1 decimal (`12.3%`)
- token amounts:
  - table/calc values: no scientific notation
  - display values: adaptive decimals with min 2 / max 6

## 3.3 Determinism rules

- no mixed formatter implementations per app (single package only)
- no implicit locale drift in critical trading values
- rounding mode standardized (`round-half-up`) for UI display
- preserve raw precision for calculations; format only at render boundary

---

## 4) Time formatting standards

Time formats by context:

- tooltip point time: `YYYY-MM-DD HH:mm:ss UTC` (or user locale toggle where enabled)
- axis tick short: adaptive (`HH:mm`, `MMM d`, `MMM d HH:mm`) by zoom level
- relative labels: `5m ago`, `2h ago`, `3d ago` for feed/status surfaces only

Rules:

- canonical internal time = epoch milliseconds UTC
- all chart computations in UTC; display-localization applied only at final format step
- bucket boundaries (1m/5m/1h/1d) computed deterministically to avoid cross-client drift

---

## 5) Anti-jitter requirements

## 5.1 Sources of jitter addressed

- frequent micro-updates causing y-axis rescale thrash
- outlier single points expanding axis abruptly
- mixed timestamp granularity from providers
- asynchronous series arrival causing redraw oscillation

## 5.2 Required mitigations

1. **Expand-only y-domain (default for live mode)**
   - y-domain may expand on new extremes
   - never shrink until explicit reset/rewindow event

2. **Hysteresis threshold for axis changes**
   - ignore domain adjustments below epsilon (e.g., <0.15% range delta)

3. **Update coalescing**
   - batch incoming points on interval (e.g., 250–500ms) before render

4. **Timestamp normalization**
   - align points to configured bucket boundaries before plotting

5. **Outlier handling strategy**
   - optional clipped preview for transient anomalies with marker indicator
   - full-range mode accessible via user toggle

6. **Animation limits**
   - disable expensive transition animations in high-frequency update mode

---

## 6) Axis stability requirements

## 6.1 Y-axis policy modes

- `fixed`: static domain (for known bounded metrics)
- `expand-only` (default live trading)
- `windowed`: rolling domain over defined lookback window

## 6.2 X-axis policy

- maintain stable visible window unless user interaction dictates otherwise
- on new tick in live mode:
  - auto-pan only when user not actively inspecting historical range
  - if user has zoomed/panned manually, suspend auto-pan with “live” resume control

## 6.3 Tick spacing

- min pixel spacing threshold for labels
- deterministic label thinning strategy to avoid overlap flicker

---

## 7) Performance and rendering constraints

- target: <16ms frame budget on common desktop for single live chart update cycle
- mobile fallback mode:
  - reduced marker density
  - lower animation fidelity
  - tooltip simplification
- decimation strategy for large historical datasets (LTTB or equivalent)
- memoize derived series transforms by `(datasetHash, configHash)`

Diagnostics emitted by wrappers:
- render duration
- points rendered
- dropped/coalesced update count
- axis recalculation count

---

## 8) Consistency contract across apps

Markets:
- high-frequency live charts and depth views use strict anti-jitter defaults.

Townhall:
- event/proposal timeline charts use stable x-domain and low-frequency updates.

FAO:
- treasury/position trend charts use deterministic compact formatting and daily/hourly buckets.

Cross-app invariants:
- same input values must produce same formatted outputs
- same chart policy profile must produce equivalent viewport behavior

---

## 9) Testing and verification strategy

## 9.1 Formatting tests

- golden tests for price/percent/token/time outputs
- locale toggle tests with deterministic baseline snapshots
- edge values: tiny decimals, very large values, zero/negative handling

## 9.2 Chart behavior tests

- axis stability fixtures under burst updates
- anti-jitter fixtures with micro-variance streams
- outlier injection tests
- user interaction lock tests (zoom/pan with live updates)

## 9.3 Visual regression

- story snapshots for each wrapper policy profile
- dark/light theme + mobile breakpoints

---

## 10) Adoption plan

Phase 1:
- build `formatting` package and migrate all number/time format calls in one app canary

Phase 2:
- introduce `chart-kit` wrappers in Markets first (highest volatility)

Phase 3:
- migrate Townhall and FAO charts to shared wrappers
- enforce lint rule preventing direct chart library imports in app feature code

Phase 4:
- remove legacy duplicated chart helpers (`spotPriceUtils`/ad hoc formatters) once parity reached

---

## 11) Acceptance mapping

This plan satisfies T627 acceptance by defining:

- **Chart abstraction boundaries**: explicit separation of wrapper responsibilities vs app/domain responsibilities.
- **Numeric/time formatting standards**: precision, determinism, timezone, and context-specific display policy.
- **Anti-jitter and axis stability requirements**: required mitigations, axis policies, and deterministic viewport behavior.
