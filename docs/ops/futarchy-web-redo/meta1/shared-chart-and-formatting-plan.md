# WEBREDO-M1-07 Shared Chart Wrappers + Formatting Utilities Plan

Status: Ready for review (T627)  
Owner: META-1 shared platform foundation  
Last updated: 2026-03-02 (UTC)  
Applies to: `apps/markets`, `apps/townhall`, `apps/fao`, and any future analytics/ops surfaces
Depends on: WEBREDO-M1-02 design system plan, WEBREDO-M1-03 shared contract client, WEBREDO-M4-04 chart stack integration, WEBREDO-M4-18 chart correctness

## 1) Purpose

Define one shared abstraction layer for chart rendering and one shared formatting layer for numeric/time output so all Futarchy web surfaces ship with:
- consistent chart behavior and interaction semantics
- deterministic, reusable number/time formatting rules
- controlled anti-jitter and axis stability behavior
- less duplication across markets/townhall/fao

This plan documents architecture and standards. It does not require selecting a final charting vendor implementation in this task.

## 2) Scope and non-goals

### In scope
- shared chart wrapper package boundaries and contracts
- adapter strategy separating domain data from chart-library specifics
- formatting utility standards (numbers, currencies, percentages, probabilities, dates/times)
- anti-jitter and axis stability policy requirements for reusable chart primitives
- performance and testing expectations for wrappers/utilities

### Out of scope (for this task)
- full implementation of all wrappers in app code
- visual design token implementation (covered by design-system plan)
- backend candle/depth normalization internals (covered by META-6)
- bespoke indicator authoring framework

## 2.1 Deliverable and acceptance lock

Required deliverable path:
- `docs/ops/futarchy-web-redo/meta1/shared-chart-and-formatting-plan.md`

Acceptance lock for T627:
- chart abstraction boundaries are explicit, layered, and enforceable via dependency constraints
- numeric and time formatting standards are deterministic, preset-driven, and shared across markets/townhall/fao
- anti-jitter and axis stability behavior is policy-based, measurable, and telemetry-observable

## 3) Shared package architecture

Create a package split with strict ownership:

- `packages/chart-core`
  - framework-agnostic chart contracts and reducers
  - axis policy calculators, jitter suppressors, sampling utilities
  - no React hooks and no direct chart-library imports

- `packages/chart-adapter-<vendor>` (initially one vendor)
  - maps `chart-core` contracts to vendor-specific series/layers/options
  - encapsulates all vendor APIs and version pinning
  - exports only adapter interface consumed by `chart-react`

- `packages/chart-react`
  - React wrappers and hooks used by apps
  - components: `TimeSeriesChart`, `DepthOverlayChart`, `MiniSparkline`, `ChartCrosshairReadout`
  - accessibility and interaction wiring

- `packages/formatting`
  - numeric formatting helpers (prices, token sizes, bps, probability, compact notations)
  - date/time formatting helpers (absolute, relative, axis labels)
  - deterministic format presets and policy objects

Design rule: app surfaces never call chart-vendor APIs directly and never hand-roll ad-hoc number/time formatting for protocol-critical values.

## 4) Chart abstraction boundaries (mandatory)

## 4.1 Layer responsibilities

1. **Domain data layer (apps + shared data access)**
   - fetches normalized candles/depth/trades/status
   - outputs canonical records (`eventTimeMs`, `value`, `sequence`, `integrity`)
   - no chart-library knowledge

2. **Chart core (pure logic)**
   - computes viewport domain, ticks, sampling stage, sync state, jitter-suppressed display spot
   - deterministic and testable with fixtures
   - no DOM/render side effects

3. **Chart adapter layer**
   - translates core output into vendor series/options
   - owns vendor performance settings and feature flags
   - must be swappable without app code changes

4. **UI wrapper layer**
   - props contract for apps
   - injects design tokens, localized labels, keyboard support, telemetry hooks
   - never mutates domain calculations from core

### 4.1.1 Dependency direction (hard boundary contract)

Allowed dependency flow (one-way):
- `apps/*` -> `packages/chart-react` -> `packages/chart-core`
- `packages/chart-react` -> `packages/chart-adapter-<vendor>`
- `packages/chart-react` and `apps/*` -> `packages/formatting`

Forbidden dependency flow:
- `apps/*` -> `packages/chart-adapter-<vendor>` (vendor leakage)
- `apps/*` -> chart-vendor package imports (policy bypass)
- `packages/chart-core` -> React or chart-vendor packages
- `packages/formatting` -> app packages or mutable runtime singletons

Enforcement:
- workspace dependency constraints + lint import rules must fail CI for forbidden flows.
- wrappers expose only typed contract surfaces; vendor options stay adapter-private.

## 4.2 Data contract boundary

Canonical chart point shape:
- `timeMs: number` (UTC epoch ms)
- `open/high/low/close?: string` (decimal string for precision-safe values)
- `value?: string`
- `volume?: string`
- `source: string`
- `sequence: number`
- `snapshotRef?: string`
- `integrity: "verified" | "stale" | "missing" | "mismatch" | "quarantined"`

Rules:
- precision-sensitive values stay as decimal strings until core conversion policy is applied
- wrapper inputs must carry integrity/freshness metadata
- wrappers cannot silently fabricate missing points; any interpolation must be marked `estimated`

## 4.3 Public wrapper API rules

Wrappers expose stable, app-safe APIs:
- `data`: canonical datasets only
- `timeframe`: enum from shared timeframe registry
- `mode`: `live | historical | replay`
- `syncState` and `degradedState` from core reducers
- `formatters`: optional overrides from `packages/formatting` presets only
- `onViewportChange`, `onCrosshairMove`, `onStateChange` callbacks

Forbidden in app-level props:
- raw chart-vendor option objects
- locale-implicit formatter callbacks not backed by shared utility policy
- ad-hoc axis recalculation callbacks

## 4.4 Cross-app integration contract (markets/townhall/fao)

- `apps/markets`
  - uses full `TimeSeriesChart` + `DepthOverlayChart` wrappers
  - consumes all `axis`, `tooltip`, and `inputEcho` numeric presets
  - enables full anti-jitter + axis commit telemetry
- `apps/townhall`
  - uses `TimeSeriesChart` and `MiniSparkline` for proposal/evaluation trend views
  - defaults to read-only interaction profile (no order-book overlays)
  - uses `headline` + `tooltip` presets and deterministic lifecycle timestamps
- `apps/fao`
  - uses `MiniSparkline` and treasury/history time-series wrappers
  - defaults to compact number presets in cards, exact presets in drill-downs
  - inherits same axis stability policy to avoid panel-level visual thrash

Contract rule: app-specific visual variants are allowed only in wrapper composition props (theme/layout), never by bypassing core axis/jitter or formatting policy.

## 4.5 Wrapper capability matrix (required)

Every shared wrapper declares the capabilities it supports so app teams compose from stable primitives instead of forking behavior.

- `TimeSeriesChart`
  - supports: synchronized crosshair, deterministic axis policy, live + historical mode, degraded-state badges
  - formatting presets: `axis`, `tooltip`, `headline`, `table`
- `DepthOverlayChart`
  - supports: book depth overlays, spread band shading, imbalance annotations
  - formatting presets: `axis`, `tooltip`, `inputEcho`
- `MiniSparkline`
  - supports: compact trend rendering with bounded tick count, optional delta badge, low-latency redraw
  - formatting presets: `headline`, `compact`
- `ChartCrosshairReadout`
  - supports: keyboard focus movement, screen-reader labels, pinned snapshot values
  - formatting presets: `tooltip`, `exact`

Governance rule: introducing a new capability requires a wrapper contract update (not app-local extension) and fixture coverage in `chart-core`/`formatting` tests.

## 5) Shared formatting standards (numeric + time)

## 5.1 General formatting policy

- **Canonical internal representation**: fixed-point decimal strings or bigint units from data/client packages.
- **Display conversion point**: only inside `packages/formatting` helpers.
- **Locale behavior**:
  - user-facing non-critical text uses user locale (fallback `en-US`)
  - protocol-critical chart axes/readouts use deterministic preset rules (same precision policy regardless of browser defaults)
- **No precision loss for execution paths**: formatted output is display-only; tx/math uses raw values.

## 5.2 Numeric formatter catalog

Provide shared helpers (illustrative names):
- `formatPrice(value, context)`
- `formatTokenAmount(value, symbol, context)`
- `formatUsd(value, context)`
- `formatProbability(value, context)` (supports 0..1 and 0..100 inputs with explicit mode)
- `formatPercent(value, context)`
- `formatBps(value, context)`
- `formatCompact(value, context)`
- `formatSignedPnl(value, context)`

Policy requirements:
- explicit precision per context (`axis`, `tooltip`, `headline`, `table`, `inputEcho`)
- deterministic rounding mode (half-away-from-zero unless domain override documented)
- optional trailing-zero trimming controlled by preset, not ad-hoc booleans per app
- signed values always include sign for deltas/PnL (`+`/`-`)
- NaN/Infinity/invalid maps to shared fallback token (`—`) with telemetry event

## 5.3 Required numeric precision presets

Minimum baseline presets:
- **Price axis**: quantum-derived decimals, stable across frames for same committed axis
- **Price tooltip**: up to instrument precision, no scientific notation
- **Probability display**:
  - market cards: 1 decimal percent (`62.3%`)
  - detailed readout: up to 2 decimals when needed
- **Token amount compact**:
  - `< 1,000`: full precision policy
  - `>= 1,000`: compact suffix (`K/M/B`) for non-execution summary views only
- **USD notional**:
  - `< $1`: up to 4 decimals
  - `$1-$10,000`: 2 decimals
  - `>= $10,000`: compact allowed in summary cards

Execution forms and confirmation dialogs must use non-compact exact display alongside any compact summary.

## 5.4 Time formatting standards

Provide shared helpers:
- `formatTimeAbsolute(timeMs, preset)`
- `formatTimeRelative(timeMs, nowMs, preset)`
- `formatTimeAxis(timeMs, timeframe, axisPreset)`
- `formatDuration(ms, preset)`

Policy requirements:
- source time is always UTC epoch ms
- parsing/normalization occurs before formatter call; formatters never guess timezone from raw strings
- chart X-axis labels use timeframe-bound deterministic templates (not auto locale heuristics that relayout unpredictably)
- tooltip time may use localized long format but must retain stable ordering and include timezone indicator where ambiguity exists
- relative-time labels refresh on deterministic cadence buckets (e.g., 1s/30s/60s) to avoid per-frame rerender churn

## 5.5 Formatting performance + determinism guardrails

- formatter factory APIs must be pure and cacheable by `(locale, preset, currency, timeframe)` key.
- no formatter may read mutable global clock/state directly; `nowMs` must be explicit input.
- axis and crosshair labels must reuse memoized formatter instances across ticks.
- formatter outputs for the same `(input, preset, locale)` tuple must be deterministic across browsers in CI snapshot tests.

## 5.6 Formatting conformance checklist (normative)

- protocol-critical values (execution prices/amounts/min-received) MUST render with non-compact exact presets in confirmation and final review surfaces.
- chart axis labels MUST use `formatTimeAxis`/numeric axis presets only; no app-local formatter callbacks.
- probability formatting MUST declare input mode (`0..1` or `0..100`) explicitly; implicit auto-detection is forbidden.
- any invalid numeric/time input rendered as fallback token (`—`) MUST emit `chart_formatting_fallback_used` telemetry.
- for the same `(input, locale, preset)` tuple, output MUST be snapshot-stable across supported browsers/locales in CI.

## 5.7 Cross-surface formatting profile baseline (markets/townhall/fao)

To prevent drift, each surface must map to the same preset IDs for equivalent value classes:

- **Markets**
  - order ticket + confirmations: `exact`
  - chart axis: `axis`
  - chart tooltip/crosshair: `tooltip`
  - market list cards: `compact`
- **Townhall**
  - proposal cards + lifecycle summaries: `headline` + `compact`
  - proposal detail metrics + trend tooltips: `tooltip`
  - timeline/event timestamps: `time.absolute.compact` for cards, `time.absolute.full` on detail
- **FAO**
  - treasury dashboard cards: `compact`
  - sale/participation action forms + confirmations: `exact`
  - treasury/history charts: `axis` + `tooltip`

Rules:
- identical value classes (e.g., probability, USD notional, event time) must use the same preset ID regardless of app surface.
- any app-specific exception requires a documented waiver with reason, expected user impact, and expiry review date.

## 5.8 Reference preset contract (implementation target)

Shared presets should be represented as versioned policy objects so wrappers can consume a stable shape across apps:

- `numberPreset`: `{ id, minDp, maxDp, roundingMode, trimTrailingZeros, compact, signMode }`
- `timePreset`: `{ id, pattern, timezoneMode, includeTzLabel, relativeCadenceMs }`
- `axisPreset`: `{ id, tickQuantum, rightPadBuckets, labelDensity, maxLabels }`

Policy notes:
- `timezoneMode` defaults to `utc` for chart axis labels and may be `local` for non-critical contextual text.
- `roundingMode` values are enum-controlled in formatting core (no app-local custom functions).
- preset IDs are immutable once released; behavior changes require a new `policyVersion`.

## 6) Anti-jitter and axis stability requirements (cross-app baseline)

These are platform-wide minima and must be implemented in `chart-core` so all apps inherit behavior.

## 6.1 Axis stability contract

- Use deterministic Y-axis candidate domain math with policy-based padding and tick quantum.
- Commit axis changes only on explicit triggers:
  - boundary breach beyond margin
  - relative range drift beyond threshold
  - viewport/timeframe change
  - data regime switch (reconnect/snapshot rollover)
- Hold committed axis if triggers do not fire.
- Commit domain + ticks + precision atomically in one reducer output.
- X-axis updates only on bucket-close or explicit viewport actions; no incidental relayout from cosmetic state.

Default policy values (override via config, not per app hardcode):
- `breachMargin = 0.15 * tickQuantum`
- `reflowPct = 0.08`
- `maxHoldMs = 30_000`
- `rightPadBuckets` fixed by timeframe profile

## 6.2 Spot jitter suppression contract

Display spot (not raw execution spot) uses deadband policy:
- keep prior display if delta is inside deadband band
- bypass suppression immediately for breakout moves
- converge within bounded lag (`maxDisplayLagMs`)
- reset suppression state on reconnect/snapshot rollover

Baseline defaults:
- `jitterBps = 2`
- `breakoutBps = 10`
- `maxDisplayLagMs = 800`
- directional color hold window `>= 200ms` to prevent strobing

## 6.3 Axis/spot correctness telemetry

Shared wrapper events (minimum):
- `chart_axis_commit`
- `chart_axis_reflow_suppressed`
- `chart_spot_jitter_suppressed`
- `chart_spot_breakout_bypass`
- `chart_formatting_fallback_used`

All events include `appSurface`, `marketId` (where relevant), `timeframe`, `policyVersion`, and degraded/sync state dimensions.

## 6.4 Measurable stability requirements

Minimum acceptance thresholds for noisy live feeds:
- Y-axis commit rate: <= 1 commit per 3 seconds at steady-state (excluding explicit trigger events).
- Axis label churn: <= 1 label set mutation per frame, and <= 5% frame-to-frame label set changes during stable windows.
- Spot suppression effectiveness: suppress >= 70% of sub-deadband micro-moves while allowing 100% breakout-bypass events.
- Max display lag conformance: 99th percentile displayed spot lag <= `maxDisplayLagMs + 100ms`.

These thresholds are verification baselines and should be tuned only through versioned policy updates.

## 6.5 Axis + jitter decision flow (normative quick-reference)

For each live tick, apply first-match-wins in this order:
1. if feed integrity is `missing|mismatch|quarantined` -> enter degraded chart state; do not commit new axis from untrusted point.
2. else if reconnect/snapshot rollover detected -> reset suppression state, recompute axis, commit atomically.
3. else if breakout threshold exceeded -> bypass deadband and update displayed spot immediately.
4. else if axis boundary breach or reflowPct threshold exceeded -> commit axis update atomically (domain+ticks+precision).
5. else if within deadband -> hold displayed spot and committed axis.
6. else -> advance displayed spot under lag cap without axis commit.

Contract:
- only one axis decision outcome per tick.
- outcome must emit matching telemetry code from §6.3.

## 7) Performance and rendering requirements

- formatter helpers must be allocation-conscious and support memoized formatter instances by locale/preset
- chart wrappers must avoid full-series object recreation per tick when data unchanged
- axis/formatter computation should be pure and benchmarked independently of rendering
- crosshair/tooltip formatting path budget: p95 <= 5ms per interaction tick
- axis label formatting must not trigger >1 reflow per frame

## 8) Testing and verification strategy

## 8.1 Unit tests
- numeric/time formatter snapshots by locale + preset
- invalid-input fallback behavior
- deterministic rounding and sign behavior
- axis/jitter reducers fixture-based replay determinism

## 8.2 Contract tests
- wrapper API conformance (forbid vendor-option leakage)
- adapter swap tests: same core inputs -> equivalent semantic outputs
- chart state transitions (`live`, `guarded`, `degraded_visual`, `degraded_data`, `halted`)

## 8.3 Integration tests
- markets/townhall/fao render same canonical formatting for shared value types
- axis stability under noisy feeds (no thrash)
- spot jitter suppression without hiding breakout moves
- timezone consistency for axis + tooltip displays

## 9) Adoption sequence

1. Implement package skeletons (`chart-core`, adapter, `chart-react`, `formatting`).
2. Migrate markets chart first (highest sensitivity) using compatibility wrappers.
3. Migrate townhall read-only trend/time-series components.
4. Migrate FAO dashboard mini-charts and treasury history panels.
5. Enable lint/CI gates preventing local ad-hoc formatter and direct vendor imports.

## 10) Governance and change control

- any change to shared formatting presets or axis/jitter policy requires:
  - changelog entry with migration note
  - fixture updates proving deterministic expectations
  - reviewer sign-off from chart correctness owner
- vendor upgrades happen in adapter package only; app-level imports remain stable
- emergency policy overrides must be runtime-configurable and telemetry-tagged

## 11) Acceptance mapping for WEBREDO-M1-07

- **Chart abstraction boundaries documented**  
  Covered by sections 3 and 4 (layer split, strict contracts, API boundaries, adapter isolation).

- **Numeric/time formatting standards defined**  
  Covered by section 5 (formatter catalog, precision presets, locale/time rules).

- **Anti-jitter and axis stability requirements captured**  
  Covered by section 6 (axis hysteresis, spot suppression defaults, telemetry requirements).

## 12) Enforcement gates (implementation follow-through)

To keep this plan enforceable (not aspirational), the following guards must be added during implementation:
- **Lint import gate**: block direct chart-vendor imports from `apps/*`; allow only `packages/chart-react` consumption.
- **Formatter gate**: block usage of raw `Intl.NumberFormat` / `Date` formatting in app chart surfaces unless routed through `packages/formatting` helpers.
- **Contract fixture gate**: each wrapper capability and state transition must have fixture coverage in `chart-core` and adapter contract tests.
- **Policy version gate**: axis/jitter policy defaults must be versioned and emitted in telemetry payloads.

These gates are required so markets/townhall/fao do not silently drift from shared chart + formatting behavior.

## 13) Definition of done

WEBREDO-M1-07 is complete when:
- this plan exists at `docs/ops/futarchy-web-redo/meta1/shared-chart-and-formatting-plan.md`
- chart-wrapper abstraction boundaries are explicit and enforceable
- shared numeric/time formatting standards are documented with deterministic presets
- anti-jitter and axis-stability baseline requirements are documented for cross-app reuse
- enforcement gates are specified to prevent app-level drift
