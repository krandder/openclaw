# WEBREDO-M1-07 — Shared Chart Wrappers + Formatting Utilities Plan

Date: 2026-02-28  
Task: T627  
Parent: T596 (META-1)

## Objective

Define a shared chart wrapper and formatting utility layer that gives Markets, Townhall, and FAO:

- one chart abstraction boundary,
- deterministic number/time formatting,
- anti-jitter behavior for live streams,
- stable and predictable axis behavior across refreshes and interactions.

---

## 1) Shared package boundaries

## 1.1 `packages/chart-kit`

Responsibilities owned by `chart-kit`:

- **rendering wrappers**: `PriceChart`, `DepthChart`, `VolumeChart`, `Sparkline`, `TimelineChart`
- **normalized series models**: `LinePoint`, `CandlePoint`, `AreaPoint`, `DepthPoint`
- **axis + viewport policy engine**: x/y domain strategy, tick density, auto-pan rules
- **interaction contract**: crosshair, hover model, tooltip payloads, zoom/pan state
- **live-update smoothing**: coalescing/throttling/hysteresis/outlier behavior
- **diagnostics hooks**: render timings, axis recalculation counts, dropped updates

Must not be owned by `chart-kit`:

- raw provider fetches (subgraph/checkpoint/rpc/supabase)
- business semantics (proposal milestones, governance-only markers)
- app layout or routing concerns

Boundary rule:
- app code passes **already-normalized data + policy profile**; wrappers own rendering mechanics.

## 1.2 `packages/formatting`

Responsibilities owned by `formatting`:

- numbers: price, probability/percent, token amount, fiat, compact large numbers
- time: UTC canonical formatting + display-localized outputs
- reusable presets for tables, cards, chips, chart ticks, and tooltips

Boundary rule:
- calculations preserve raw precision; formatting is applied only at display boundaries.

---

## 2) Chart wrapper API contract

All wrappers follow one conceptual contract:

Inputs:

- `series`: normalized typed series points (no raw provider payloads)
- `policyProfile`: `market-live | market-static | governance-timeline | treasury-trend`
- `xDomain`: optional fixed/range override
- `yDomainPolicy`: `fixed | expand-only | windowed`
- `stabilityPolicy`: `strict | balanced | responsive`
- `displayConfig`: theme tokens + density mode + mobile mode

Outputs/events:

- `onHover(payload)`
- `onZoom(range)`
- `onViewportChange(viewState)`
- `onDiagnostics(metrics)`

Guarantees:

- same input + same policy profile => same viewport behavior and tick generation
- same numeric/time value + same formatter preset => same string output across apps

---

## 3) Numeric formatting standards (`packages/formatting`)

## 3.1 Canonical formatter families

- `formatPrice(value, opts)`
- `formatPercent(value, opts)`
- `formatTokenAmount(value, opts)`
- `formatFiat(value, opts)`
- `formatCompact(value, opts)`

No ad-hoc `Intl.NumberFormat` instantiation inside app features.

## 3.2 Precision defaults

Price:

- `>= 1000`: 2 decimals
- `1..999.999`: 3 decimals
- `< 1`: 4–6 significant digits (max capped by preset)

Percent/probability:

- standard views: 2 decimals (`12.34%`)
- compact badges: 1 decimal (`12.3%`)

Token amounts:

- no scientific notation in user-facing outputs
- display presets: min 2 decimals, max 6 (unless explicitly overridden)

Compact numbers:

- `1_200 -> 1.2K`, `2_500_000 -> 2.5M`
- stable suffix set across all apps (`K`, `M`, `B`, `T`)

## 3.3 Determinism requirements

- rounding mode: **round-half-up** for all display formatters
- no implicit locale drift for trading-critical values
- preserve sign for negative-zero edge cases consistently by preset policy
- raw numeric values are never mutated by formatter functions

---

## 4) Time formatting standards

Canonical internal representation:

- epoch milliseconds UTC

Display presets:

- chart tooltip timestamp: `YYYY-MM-DD HH:mm:ss UTC`
- axis tick short: adaptive by zoom (`HH:mm`, `MMM d`, `MMM d HH:mm`)
- relative time (`5m ago`, `2h ago`) allowed for feed/card UI, not canonical chart tooltip mode

Rules:

- bucket boundaries (1m, 5m, 1h, 1d) computed in UTC
- localization happens only as a final display step
- all clients use the same bucket-rounding function to avoid cross-client drift

---

## 5) Anti-jitter requirements (mandatory)

## 5.1 Jitter sources to neutralize

- y-axis thrashing from micro price movement
- asynchronous series arrivals causing redraw oscillation
- mismatched timestamp granularity
- outlier spikes briefly exploding domain scale

## 5.2 Required mitigations

1. **Expand-only default in live mode**
   - y-domain may expand for new extrema
   - y-domain must not shrink until explicit reset/rewindow

2. **Axis hysteresis threshold**
   - ignore domain changes smaller than epsilon
   - baseline epsilon: 0.15% domain delta (policy-overridable)

3. **Update coalescing**
   - batch incoming live points in a 250–500ms window
   - render once per batch, not per transport event

4. **Timestamp normalization before render**
   - snap points to configured bucket boundaries
   - dedupe conflicts by deterministic last-write rule per bucket

5. **Outlier guardrail mode**
   - optional transient clipping with explicit marker
   - users can switch to full-range mode to inspect anomaly

6. **Animation degradation in high-frequency mode**
   - disable heavy transitions when update rate exceeds policy threshold

---

## 6) Axis stability requirements (mandatory)

## 6.1 Y-axis policies

- `fixed`: static min/max
- `expand-only`: live default
- `windowed`: rolling domain for lookback windows

Requirements:

- no tick label flicker from non-deterministic thinning
- deterministic tick generator for same domain + width + density

## 6.2 X-axis policies

- maintain current visible window unless policy/user action says otherwise
- live auto-pan only if user is not inspecting historical data
- when user pans/zooms away from live edge, suspend auto-pan and expose "resume live"

## 6.3 Tick density control

- enforce minimum pixel spacing before rendering label
- deterministic thinning order (drop every Nth by stable index rule)
- avoid alternating label sets frame-to-frame under minor width changes

---

## 7) Policy profiles by surface

Markets (`market-live`):

- `yDomainPolicy: expand-only`
- `stabilityPolicy: strict`
- coalescing enabled, outlier guardrail enabled

Townhall (`governance-timeline`):

- low-frequency updates, stable timeline ticks
- `yDomainPolicy: fixed` or `windowed` depending on metric

FAO (`treasury-trend`):

- hour/day buckets by default
- deterministic compact formatting for large treasury values
- responsive stability profile with reduced animation

Cross-app invariants:

- identical values + identical presets produce identical labels
- identical policy profiles produce equivalent axis/viewport behavior

---

## 8) Performance + observability requirements

Targets:

- single live update render cycle: aim `< 16ms` on common desktop hardware
- mobile fallback: reduced marker density + simplified tooltips + lower animation fidelity

Required diagnostics per wrapper:

- render duration
- points rendered
- coalesced/dropped update count
- axis recalculation count
- policy profile in use

---

## 9) Testing + verification strategy

## 9.1 Formatting tests

- golden tests for price/percent/token/fiat/compact/time outputs
- locale regression tests with fixed baseline snapshots
- edge cases: tiny decimals, huge values, zero, negative, boundary transitions

## 9.2 Chart behavior tests

- axis stability fixtures under burst updates
- micro-variance anti-jitter fixtures
- outlier injection scenarios
- user interaction lock tests (manual pan/zoom while live stream continues)

## 9.3 Visual regression

- story snapshots by wrapper + policy profile
- light/dark theme and mobile breakpoints

---

## 10) Adoption sequence

1. Implement `packages/formatting` and migrate formatter calls in one canary surface.
2. Introduce `packages/chart-kit` wrappers in Markets first (highest volatility).
3. Migrate Townhall and FAO to shared wrappers and presets.
4. Add lint guardrail: disallow direct chart-library imports in feature modules.
5. Remove legacy duplicated chart/format helpers after parity verification.

---

## 11) Acceptance mapping

This plan satisfies T627 acceptance:

- **Chart abstraction boundaries documented**: shared ownership split between wrapper layer and app/domain code is explicit.
- **Numeric/time formatting standards defined**: canonical formatter families, precision defaults, and deterministic rules are specified.
- **Anti-jitter and axis stability requirements captured**: mandatory mitigation set and deterministic axis behavior requirements are defined.