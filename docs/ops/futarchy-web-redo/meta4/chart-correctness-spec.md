# WEBREDO-M4-18 — Chart Correctness Spec (axis stability + spot jitter)

Task: T688  
Parent: T599 (META-4)  
Status: Draft for review  
Date: 2026-02-28  
Owner: coder

## 1) Objective

Define deterministic chart correctness requirements for axis stability and spot jitter control, with reproducible fixture-driven validation.

Scope:
- deterministic y/x axis behavior under live updates and viewport changes,
- spot jitter suppression criteria and update filters,
- reproducible fixture suite for regression validation.

Non-goals:
- introducing new charting libraries,
- replacing feed infrastructure,
- optimizing non-correctness visual styles.

---

## 2) Deterministic axis behavior rules (required)

### 2.1 Axis mode definitions

Supported y-axis modes:
- `AUTO_STABLE`
- `AUTO_EXPAND_ONLY`
- `MANUAL_LOCKED`

Supported x-axis modes:
- `LIVE_SCROLL`
- `LIVE_PINNED`
- `HISTORICAL_WINDOW`

Mode must be explicit in chart state and persisted across refresh.

### 2.2 Y-axis determinism rules

For `AUTO_STABLE`:
- compute candidate range from visible data + configured padding,
- apply hysteresis band before rescale (no rescale if candidate remains within `stableBandPct`),
- limit rescale frequency to max once per `rescaleIntervalMs`.

For `AUTO_EXPAND_ONLY`:
- axis may expand immediately when out-of-range,
- axis may contract only after cooldown window and stable confirmation count.

For `MANUAL_LOCKED`:
- no automatic rescale from data updates,
- only user explicit reset/zoom can change bounds.

### 2.3 X-axis determinism rules

`LIVE_SCROLL`:
- keep right-edge anchored to latest committed timestamp,
- append points without retroactive timestamp reordering.

`LIVE_PINNED`:
- keep fixed right edge while new points arrive offscreen until user opts to jump.

`HISTORICAL_WINDOW`:
- no auto-shift on live points; display stable historical interval.

### 2.4 Axis transition constraints

- axis transitions must be monotonic in one render transaction,
- no more than one axis recompute per frame,
- y-axis snap changes larger than `maxStepPct` require interpolation over bounded transition frames,
- disable interpolation in reduced-motion mode.

### 2.5 Outlier handling

- mark outlier samples by deterministic threshold policy,
- outliers may influence tooltip values but not force immediate y-axis collapse/expansion unless sustained,
- sustained outlier rule: `n` consecutive outliers or `durationMs` threshold.

### 2.6 Deterministic config constants

Required config constants (versioned):
- `stableBandPct`
- `rescaleIntervalMs`
- `contractCooldownMs`
- `maxStepPct`
- `outlierSigmaThreshold`
- `sustainedOutlierCount`

---

## 3) Jitter suppression criteria (required)

### 3.1 Jitter definition

Spot jitter is defined as rapid oscillation in displayed spot marker/line that is not economically meaningful relative to tick size, precision, and configured noise thresholds.

### 3.2 Suppression pipeline

Apply deterministic pipeline in order:
1. timestamp normalization,
2. dedupe identical-value consecutive ticks,
3. minimum-delta filter,
4. optional median/EMA smoothing (policy versioned),
5. max update-rate throttling for render.

### 3.3 Minimum-delta criteria

Do not update displayed spot value if:
- `abs(newSpot - currentSpot) < max(tickSize, minDisplayDelta)`
- AND elapsed time since last displayed update < `minDisplayIntervalMs`

Bypass condition:
- if cumulative suppressed delta exceeds `forceUpdateDelta`, flush update.

### 3.4 Render update throttling

- max visual spot updates per second configurable (`spotFpsCap`),
- data stream ingestion remains full-fidelity; only render path throttled,
- final value at each throttle window must be latest accepted sample.

### 3.5 Spike and reversal handling

- single-sample spikes beyond `spikeThresholdPct` require confirmation sample before display,
- immediate reversal within debounce window may collapse to one net update,
- sustained move bypasses suppression after confirmation threshold.

### 3.6 Jitter guardrail invariants

- suppression must not reorder timestamps,
- suppression must not hide net directional move beyond configured bound,
- displayed spot must converge to true latest accepted value within bounded lag (`maxDisplayLagMs`).

### 3.7 User-facing controls

- expose mode indicator (`Raw`, `Stabilized`) where applicable,
- provide tooltip metadata: `rawSpot`, `displayedSpot`, `suppressedTickCount`,
- default mode must favor correctness + readability policy.

---

## 4) Reproducible fixture-based validation cases (required)

### 4.1 Fixture schema

Each fixture includes:
- `fixtureId`
- `configVersion`
- `axisMode`
- `inputTicks[]` (timestamp, price, volume, flags)
- `expectedAxisFrames[]`
- `expectedDisplayedSpot[]`
- `expectedSuppressionStats`

### 4.2 Mandatory fixture categories

- stable low-noise live feed,
- high-frequency micro-jitter feed,
- single outlier spike + recovery,
- sustained trend breakout,
- feed gap + delayed burst,
- historical window with incoming live ticks.

### 4.3 Deterministic assertions

Per fixture assert:
- axis bounds sequence equals expected frames,
- rescale event count equals expected,
- displayed spot sequence equals expected,
- suppression counters within strict tolerance (or exact where deterministic),
- max display lag does not exceed bound.

### 4.4 Cross-platform reproducibility

- fixture runner must produce identical outputs across supported environments for same policy version,
- floating-point operations must use canonical rounding strategy in test harness,
- any policy/config change requires fixture baseline version bump.

### 4.5 Regression gating

- fixture suite required in CI pre-merge for chart correctness changes,
- failures in axis/jitter fixtures block release,
- flaky fixture policy: fix determinism root cause; no blind retries.

---

## 5) Error taxonomy and observability

Canonical error/warn codes:
- `AXIS_RECOMPUTE_OVER_BUDGET`
- `AXIS_UNSTABLE_TRANSITIONS`
- `SPOT_JITTER_SUPPRESSION_OVERFLOW`
- `SPOT_DISPLAY_LAG_EXCEEDED`
- `FIXTURE_OUTPUT_MISMATCH`

Required telemetry:
- `chart_axis_rescaled`
- `chart_spot_suppressed`
- `chart_spot_forced_update`
- `chart_fixture_validation_failed`

Required dimensions:
- marketId
- timeframe
- axisMode
- configVersion
- jitterSuppressionMode

---

## 6) Validation scenarios

1. Stable market, tiny fluctuations:
   - axis remains stable, jitter suppressed without directional drift.
2. Breakout move:
   - axis expands deterministically, suppression bypasses sustained move.
3. Spike then immediate reversal:
   - one net visual update after confirmation.
4. Historical window while live feed arrives:
   - x-axis remains locked, no unintended shifts.
5. Fixture replay after config bump:
   - baseline update required and deterministic outputs verified.

---

## 7) Acceptance mapping

- **Deterministic axis behavior rules** → Section 2 defines y/x axis modes, transition constraints, outlier handling, and versioned constants.
- **Jitter suppression criteria** → Section 3 defines suppression pipeline, delta/throttle/spike rules, and invariants.
- **Reproducible fixture-based validation cases** → Section 4 defines fixture schema, categories, deterministic assertions, and CI gating.
