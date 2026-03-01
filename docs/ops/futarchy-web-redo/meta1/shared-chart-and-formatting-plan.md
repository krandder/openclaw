# WEBREDO-M1-07 — Shared Chart Wrappers + Formatting Utilities Plan

Date: 2026-03-01  
Task: T627  
Parent: T596 (META-1 Shared Platform Foundation)

## Objective

Define one shared chart-wrapper layer and one shared formatting layer used by **Markets**, **Townhall**, and **FAO** so all three surfaces get:

- consistent chart behavior and interaction semantics,
- deterministic numeric/time formatting,
- anti-jitter handling for live updates,
- stable axis behavior under noisy data.

This is an architecture + standards plan. It does not lock a specific charting vendor in this task.

---

## 1) Shared abstraction boundaries

## 1.1 Layer model (hard boundary)

1. **Domain data layer (apps + shared data access)**
   - Fetches and normalizes candles/trades/depth/events.
   - Emits canonical records (`timeMs`, values, source, sequence, integrity).
   - Must not import chart-library APIs.

2. **Chart core (`packages/chart-core`)**
   - Pure, deterministic logic for axis policy, tick generation, viewport state, and anti-jitter reducers.
   - Testable without DOM/framework.
   - Must not import React or chart vendor packages.

3. **Chart adapter (`packages/chart-adapter-<vendor>`)**
   - Converts chart-core outputs into vendor-specific series/options.
   - Owns vendor versioning and compatibility shims.
   - Is the *only* place where vendor APIs are referenced.

4. **UI wrappers (`packages/chart-react`)**
   - App-facing React components/hooks (e.g., `TimeSeriesChart`, `DepthOverlayChart`, `MiniSparkline`).
   - Wires accessibility, interactions, and telemetry hooks.
   - Must not re-implement core axis/jitter math.

5. **Formatting (`packages/formatting`)**
   - Shared numeric/time formatter families and presets.
   - Deterministic formatting policy used by wrappers and UI surfaces.
   - No app-specific ad-hoc formatting for protocol-critical values.

## 1.2 Canonical chart point contract

Required input shape into wrappers/core:

- `timeMs: number` (UTC epoch ms)
- `value?: string` (precision-safe decimal string)
- `open/high/low/close?: string`
- `volume?: string`
- `sequence: number`
- `source: string`
- `integrity: "verified" | "stale" | "missing" | "mismatch" | "quarantined"`
- `estimated?: boolean` (explicitly marks interpolated/synthetic points)

Contract rules:

- Precision-sensitive values stay as strings until formatting/render boundary.
- Missing points are never silently fabricated.
- Ordering is deterministic via `(timeMs, sequence)`.

## 1.3 Wrapper API constraints

Allowed app-facing props/events (conceptual):

- `series`
- `timeframe`
- `mode: live | historical | replay`
- `policyProfile`
- `onViewportChange`, `onCrosshairMove`, `onStateChange`

Forbidden at app boundary:

- raw vendor option blobs,
- direct app callbacks that override axis/jitter internals,
- app-local ad-hoc formatter functions for chart axes/tooltips.

## 1.4 Cross-surface policy reuse

- **Markets**: full live charts + depth overlays; strict stability profile.
- **Townhall**: trend/timeline charts; read-mostly interaction profile.
- **FAO**: compact sparklines + history charts; compact + exact formatting presets.

Invariant: same input data + same policy profile + same formatter preset => same semantic output across apps.

---

## 2) Formatting standards

## 2.1 Numeric formatter families (shared)

Provide shared functions (names may vary, behavior must match):

- `formatPrice(value, preset)`
- `formatPercent(value, preset)`
- `formatProbability(value, preset)`
- `formatTokenAmount(value, preset)`
- `formatUsd(value, preset)`
- `formatCompact(value, preset)`
- `formatSignedDelta(value, preset)`

Requirements:

- deterministic rounding mode: **round-half-up**,
- context-driven precision via presets (not scattered booleans),
- no scientific notation in end-user outputs unless explicitly requested,
- invalid/NaN/Infinity -> shared fallback token (`—`) + telemetry event,
- formatting must never mutate or replace canonical raw values.

## 2.2 Required numeric presets

- **Axis price**: stable precision for committed axis window.
- **Tooltip price**: exact enough for instrument precision.
- **Probability/percent**:
  - summary/card: 1 decimal
  - detailed/chart tooltip: up to 2 decimals
- **Token amount**:
  - exact preset for execution/confirmation contexts,
  - compact preset for non-execution summary only.
- **USD**:
  - `<1`: up to 4 decimals
  - `1..10,000`: 2 decimals
  - `>=10,000`: compact allowed for summaries

## 2.3 Time formatter families (shared)

- `formatTimeAbsolute(timeMs, preset)`
- `formatTimeRelative(timeMs, nowMs, preset)`
- `formatTimeAxis(timeMs, timeframe, preset)`
- `formatDuration(ms, preset)`

Time rules:

- canonical source time is UTC epoch ms,
- axis labels use deterministic timeframe templates,
- tooltip absolute time includes timezone indicator when ambiguity exists,
- relative-time updates run on cadence buckets (no per-frame clock churn),
- timezone conversion/localization is display-only and centralized.

## 2.4 Determinism + performance guardrails

- formatter instances are memoized by `(locale, preset, currency, timeframe)`,
- no hidden dependence on global mutable clock (pass `nowMs` explicitly),
- same tuple `(input, preset, locale)` must match snapshot output in CI across browsers.

---

## 3) Anti-jitter requirements (mandatory)

Implemented in `chart-core`, inherited by all wrappers.

## 3.1 Jitter suppression policy

- Define deadband around current displayed value (`jitterBps`).
- If new point delta is within deadband, hold previous display value.
- If delta crosses breakout threshold (`breakoutBps`), bypass suppression immediately.
- Enforce bounded convergence (`maxDisplayLagMs`) so displayed spot cannot drift indefinitely.
- Reset suppression state on reconnect/snapshot rollover.

Baseline defaults (versioned policy):

- `jitterBps = 2`
- `breakoutBps = 10`
- `maxDisplayLagMs = 800`

## 3.2 Feed-coalescing requirements

- Batch inbound live updates (250–500ms policy window).
- One render pass per batch.
- Deterministic ordering/dedupe inside each bucket.

## 3.3 Outlier behavior

- Outlier handling is explicit (clipped/flagged), never silent.
- If clipping mode is enabled, chart must expose anomaly markers and full-range override.

---

## 4) Axis stability requirements (mandatory)

## 4.1 Y-axis stability contract

- Domain computed by deterministic policy with configured padding/tick quantum.
- Axis updates are committed only on explicit triggers:
  - boundary breach beyond margin,
  - material range drift threshold,
  - viewport/timeframe change,
  - data regime switch (reconnect/snapshot rollover).
- Domain + ticks + precision commit atomically.
- Default live policy is **expand-only** unless profile overrides.

Baseline defaults (versioned policy):

- `breachMargin = 0.15 * tickQuantum`
- `reflowPct = 0.08`
- `maxHoldMs = 30_000`

## 4.2 X-axis stability contract

- Keep viewport unless user action or policy profile requests move.
- In live mode, auto-pan only when user is pinned to live edge.
- If user pans away, suspend auto-pan and show `Resume live` affordance.
- Label thinning uses deterministic index-based strategy to avoid flicker.

## 4.3 Stability telemetry

Minimum shared events:

- `chart_axis_commit`
- `chart_axis_reflow_suppressed`
- `chart_spot_jitter_suppressed`
- `chart_spot_breakout_bypass`
- `chart_formatting_fallback_used`

Required dimensions:

- `appSurface`, `policyProfile`, `timeframe`, `policyVersion`, `degradedState`.

## 4.4 Measurable quality targets

Under steady noisy live feed baseline:

- axis commits <= 1 / 3s (excluding explicit trigger actions),
- label-set churn <= 5% frame-to-frame in stable windows,
- suppress >= 70% of sub-deadband micro-moves,
- 99p display lag <= `maxDisplayLagMs + 100ms`.

---

## 5) Verification strategy

## 5.1 Unit tests

- formatter snapshot tests by preset + locale,
- rounding/sign/invalid-input edge cases,
- axis and jitter reducer fixtures with deterministic replay.

## 5.2 Contract tests

- wrapper API rejects vendor-option leakage,
- adapter swap parity: same core input => equivalent semantic outputs,
- policy profile conformance checks.

## 5.3 Integration tests

- Markets/Townhall/FAO parity for shared formatting outputs,
- live-update stability tests (no axis thrash),
- jitter suppression + breakout bypass behavior,
- timezone consistency for axis and tooltip timestamps.

---

## 6) Adoption sequence

1. Scaffold `chart-core`, vendor adapter, `chart-react`, and `formatting` packages.
2. Migrate Markets first (highest volatility and strictest correctness needs).
3. Migrate Townhall charts/sparklines.
4. Migrate FAO history/sparkline surfaces.
5. Add lint/CI guardrails:
   - disallow direct chart-vendor imports in feature modules,
   - disallow local ad-hoc formatters for covered value types.

---

## 7) Acceptance mapping (T627)

- **Chart abstraction boundaries documented**: Section 1 defines strict layer ownership and API constraints.
- **Numeric/time formatting standards defined**: Section 2 defines formatter families, presets, and determinism rules.
- **Anti-jitter and axis stability requirements captured**: Sections 3 and 4 define mandatory policies, defaults, telemetry, and measurable targets.
