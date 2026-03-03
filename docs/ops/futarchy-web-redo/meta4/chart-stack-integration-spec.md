# WEBREDO-M4-04 High-Performance Chart Stack Integration Spec (Candles + Depth Overlays)

Task: T674  
Parent: T599 (META-4)  
Status: Execution-ready  
Date: 2026-03-03  
Owner: coder

Depends on: WEBREDO-M3-03 quoter contract, WEBREDO-M3-10 degraded-mode policy, WEBREDO-M4-03 market detail panel contract, META-1 shared data/error taxonomy  
Scope: Market terminal chart surface (`apps/townhall` or successor route) for synchronized candle chart + depth overlays with resilient degraded behavior.

## 1) Purpose

Define the chart integration contract for rendering OHLC candles with depth overlays at terminal-grade responsiveness, while preserving execution trust under variable feed quality.

This spec answers:
- What frame-time and data-latency budgets must the chart stack meet?
- How are candle and depth layers synchronized to a single market clock/snapshot?
- What behavior is required when feeds degrade, desync, or become unavailable?

This spec defines runtime behavior and data contracts. It does not define final visual theme tokens or exchange backend internals.

## 2) In scope and non-goals

In scope:
- chart stack architecture contract (render lanes, data lanes, state model)
- performance budgets and adaptive sampling/downshifting strategy
- synchronization rules for candles + order-book depth overlays
- degraded/stale/missing feed fallback behavior and CTA implications
- telemetry required to verify performance and data integrity

Out of scope:
- order-matching engine internals
- wallet signing and transaction submission UX details
- custom indicator library beyond baseline overlays in this spec

## 3) Product principles

1. **Execution context over decoration**: chart updates must prioritize correctness and freshness over visual smoothness.
2. **One timebase, many layers**: candles and depth overlays must resolve against a shared timestamp domain and snapshot contract.
3. **Graceful degradation, explicit confidence**: degraded rendering/data modes are allowed only when clearly labeled and policy-gated.
4. **Deterministic fallbacks**: under stress, behavior follows predictable reduction stages, not ad-hoc dropping.
5. **Fail closed for execution-critical mismatches**: if overlay/candle integrity checks fail beyond tolerance, execution actions are blocked per policy.

## 4) Canonical chart stack model

### 4.1 Render surfaces

The market terminal chart stack is composed of synchronized surfaces:

1. **Primary price pane**
   - OHLC candles (or bars at high compression)
   - optional mid/mark line
   - trade markers (if enabled by policy)

2. **Depth overlay layer (on primary pane)**
   - bid/ask cumulative depth curves or stepped bands
   - top-of-book spread corridor
   - optional imbalance tint

3. **Auxiliary depth histogram lane (optional)**
   - rendered only on wide layouts or when user enables detailed depth lane

4. **Shared crosshair and axis layer**
   - synchronized X (time) and Y (price) references
   - readouts for both candle and depth values at cursor position

### 4.2 Data channels

The stack consumes three normalized channels:

- `candles_channel`
  - timeframe-bucketed OHLCV updates
- `depth_channel`
  - incremental L2 deltas + periodic full snapshots
- `clock_channel`
  - trusted market clock + sequence refs for reconciliation

Each payload must include:
- `marketId`
- `source`
- `receivedAtMs` (client receive)
- `eventTimeMs` (producer/event time)
- `sequence` (monotonic per channel)
- `snapshotRef` (nullable on incremental until bound)
- `integrity` (`verified|stale|missing|mismatch|quarantined`)

### 4.3 Runtime chart state

Global chart state is one of:
- `initializing`
- `live`
- `guarded`
- `degraded_visual`
- `degraded_data`
- `halted`

Precedence: `halted > degraded_data > degraded_visual > guarded > live > initializing`.

State derivation inputs:
- feed freshness (candle/depth/clock)
- feed synchronization confidence
- render-loop health (frame budget misses)
- integrity checks (sequence continuity, snapshot alignment)

## 5) Performance budgets and SLOs

All budgets are defaults and policy-configurable.

### 5.1 Frame and interaction budgets

- **Render FPS target (active tab):**
  - target: 60 FPS
  - minimum acceptable sustained: 30 FPS
- **Frame time budget (p95):** `<= 16.7ms`
- **Frame time hard threshold (p99):** `<= 33.3ms`
- **Crosshair move latency (input-to-paint p95):** `<= 20ms`
- **Zoom/pan response start (p95):** `<= 50ms`

Policy response:
- if p95 frame time > 16.7ms for 10s -> enter adaptive sampling stage 1
- if p95 frame time > 33.3ms for 10s -> stage 2 and mark `degraded_visual`
- if persistent > 33.3ms for 60s -> stage 3 and emit operator warning

### 5.2 Data latency and freshness budgets

- **Candle update end-to-end latency (event to paint p95):** `<= 800ms`
- **Depth update end-to-end latency (event to paint p95):** `<= 400ms`
- **Clock skew vs trusted clock:** `<= 250ms`
- **Staleness thresholds:**
  - soft stale warning: no update for `> 2s` (depth), `> 1 bucket interval` (candles)
  - hard stale/block threshold: no update for `> 5s` (depth) or `> 3 bucket intervals` (candles)

If hard stale is reached on any execution-critical feed, chart state cannot remain `live`.

### 5.3 Data volume limits per viewport

- Max visible candles before mandatory aggregation/downsample: `4,000`
- Max depth points per side before simplification: `1,500`
- Max overlay draw primitives per frame (combined): `12,000`

If limits are exceeded, sampling/aggregation rules in section 6 must apply before paint.

Launch-gate performance pass/fail:
- PASS requires p95 frame time <= 16.7ms on baseline datasets and no sustained dips below 30 FPS > 5s,
- NO_GO if stage 3 (`degraded_visual`) is entered on baseline dataset under normal feed conditions.

## 6) Sampling and adaptive degradation strategy

The chart stack must use deterministic stages with hysteresis.

### 6.1 Stage model

- **Stage 0 (normal)**
  - full-resolution candles for current timeframe
  - full configured depth levels (up to policy cap)

- **Stage 1 (light simplification)**
  - candle decimation for off-screen/preload data
  - depth point thinning using value-preserving simplifier (e.g., largest-triangle or monotonic step compression)
  - preserve top-of-book and near-mid precision zone (see 6.2)

- **Stage 2 (aggressive simplification)**
  - switch candles to pre-aggregated bins at viewport-dependent resolution
  - cap depth points to near-mid + sampled tails
  - reduce overlay redraw cadence to max 20Hz while keeping crosshair at input rate

- **Stage 3 (survival mode / degraded_visual)**
  - freeze non-critical animations
  - render candles + top-of-book corridor only
  - optional depth lane hidden by default with “Show anyway” override

Recovery hysteresis:
- downshift on threshold breach for continuous 10s
- upshift only after 30s below prior threshold to avoid oscillation

### 6.2 Price-distance aware depth sampling

Depth precision must be biased near executable prices:

- **Zone A (near-mid):** within ±0.50% from mid
  - keep full resolution (no thinning except exact duplicate collapse)
- **Zone B (mid-range):** ±0.50% to ±2.00%
  - sample to retain shape inflection points, max 1/2 base density
- **Zone C (far-tail):** beyond ±2.00%
  - coarse sampling allowed, max 1/5 base density

Hard rule: top-of-book levels and best bid/ask must never be sampled out.

### 6.3 Timeframe-aware candle sampling

For high-zoom-out ranges:
- derive displayed candles from canonical bucket hierarchy (e.g., 1m -> 5m -> 15m -> 1h)
- never aggregate from already downsampled client artifacts when server canonical buckets are available
- if only client aggregation is possible, mark display as `Estimated aggregation`

## 7) Overlay synchronization and integrity rules

### 7.1 Shared synchronization keys

A synchronized chart frame requires:
- same `marketId`
- aligned `snapshotRef` between candle/depth datasets (or explicit incremental bridge from same ref)
- event-time alignment within tolerance (`|candle.eventTimeMs - depth.eventTimeMs| <= 1000ms` for active cursor readout)
- monotonic `sequence` continuity per channel

### 7.2 Sync states

Overlay/candle sync state:
- `synced`
- `near_synced` (within relaxed tolerance, warning badge)
- `out_of_sync`
- `unknown`

Default tolerances:
- strict: `<= 500ms`
- relaxed: `<= 2000ms`

Mapping:
- strict pass -> `synced`
- strict fail + relaxed pass -> `near_synced`
- relaxed fail or snapshot mismatch -> `out_of_sync`
- missing refs/clock -> `unknown`

### 7.3 UI behavior by sync state

- `synced`
  - normal rendering and interaction
- `near_synced`
  - render continues with visible warning chip (“Depth slightly delayed”)
  - execution allowed only if other guards are green
- `out_of_sync`
  - overlays remain visible but marked non-authoritative
  - comparative readouts (e.g., depth-at-candle-time) disabled
  - execution CTAs tied to chart context must be blocked until resync
- `unknown`
  - treat as guarded/degraded-data based on missing signal duration

### 7.4 Crosshair/readout synchronization

Crosshair readout contract:
- X-axis hover time snaps to nearest candle bucket boundary
- depth readout interpolates/chooses nearest event at or before snapped time
- if no depth event within tolerance window, display `Depth unavailable at cursor time`
- never mix candle value from one time and depth value from another without explicit stale indicator

## 8) Degraded feed and fallback behavior

### 8.1 Feed degradation tiers

Per channel degradation:
- `healthy`
- `stale_soft`
- `stale_hard`
- `missing`
- `mismatch`

Top-level chart mode mapping:
- any `mismatch` on candle/depth/clock -> `halted` (or `degraded_data` if policy allows read-only continuation)
- any `stale_hard` on depth with healthy candles -> `degraded_data`
- any `stale_hard` on candles -> `degraded_data` with last-known candles clearly marked
- simultaneous hard stale/missing on candles + depth -> `halted`

### 8.2 Deterministic fallback sequence

When depth feed degrades:
1. hold last valid depth snapshot (max hold: 5s) with stale timer badge
2. continue candle updates; label overlay as `Depth stale`
3. hide dynamic imbalance/heat tint first
4. if stale beyond hard threshold, disable depth-derived readouts and CTAs relying on depth conditions
5. if feed recovers with fresh snapshotRef, resume and clear stale indicators

When candle feed degrades:
1. hold last complete candle set with “Price chart stale” marker
2. keep depth updates if available but prevent implying real-time candle/depth coherence
3. block actions requiring fresh candle context (timeframe triggers, chart-anchored conditional controls)
4. on recovery, rebase viewport using newest canonical bucket boundary

When clock/sync channel degrades:
- do not claim synced mode
- shift to `near_synced` or `unknown`
- if skew exceeds hard policy, move to `halted` for execution-critical surfaces

### 8.3 Read vs execute policy in degraded states

- Read-only chart visibility should remain available whenever integrity is not contradicted.
- Any chart-derived execution affordance must fail closed when:
  - sync state is `out_of_sync`/`unknown` beyond policy window
  - relevant feed is `stale_hard|missing|mismatch`
  - confidence cannot be established from clock channel

Copy requirements:
- use `Stale` for expired display data
- use `Estimated` for extrapolated/interpolated views
- use `Out of sync` for candle/depth mismatch

## 9) Interaction rules under load

- Pan/zoom must operate on currently available sampled dataset without blocking UI thread on full-res fetch.
- Data ingest/parsing must occur off main thread where supported.
- Crosshair remains interactive even in stage 2/3 degradation.
- Timeframe switches trigger atomic dataset swap; partial swaps are disallowed unless marked `Loading` with old frame frozen.
- User toggles that increase render cost (e.g., detailed depth lane) may be auto-disabled in stage 3 with explanatory toast/banner.

## 10) Telemetry and audit requirements

Minimum events:
- `chart_stack_initialized`
- `chart_frame_budget_breached`
- `chart_sampling_stage_changed`
- `chart_sync_state_changed`
- `chart_feed_degraded`
- `chart_feed_recovered`
- `chart_execution_guard_blocked`

Required dimensions:
- `marketId`, `timeframe`, `samplingStage`, `chartState`
- `candleFreshnessMs`, `depthFreshnessMs`, `clockSkewMs`
- `syncState`, `snapshotRefCandle`, `snapshotRefDepth`
- `fpsP50`, `fpsP95`, `frameTimeP95`, `renderPrimitiveCount`
- `blockReasonCode` when any execution guard is applied

Audit record for each blocked action tied to chart context:
- latest sync state + tolerances
- freshness ages by channel
- sampling stage at decision time
- visible warning badges and top-severity reason

## 11) Test and verification requirements

Must pass:
- frame-budget regression tests at representative datasets (low/med/high density)
- sampling-stage transition tests with hysteresis validation
- depth sampling tests proving near-mid precision retention and top-of-book preservation
- sync-state reducer tests (strict/relaxed/out-of-sync/unknown)
- degraded fallback tests for depth-only, candle-only, and clock degradation
- CTA gating tests ensuring fail-closed behavior on `out_of_sync`, `stale_hard`, and `mismatch`
- copy snapshot tests for required degraded/sync labels

Benchmark scenarios (minimum):
- 1d view with dense depth + active crosshair movement
- 7d zoomed-out view requiring candle aggregation
- simulated burst depth deltas (high update frequency)
- feed interruption/recovery with snapshotRef rollover

## 12) Acceptance mapping for WEBREDO-M4-04

- **Render performance budgets and sampling strategy**  
  Covered in sections 5 and 6 with frame/data budgets, viewport limits, and deterministic adaptive sampling stages.

- **Overlay synchronization rules**  
  Covered in section 7 with shared sync keys, sync-state taxonomy, tolerances, and crosshair/readout constraints.

- **Fallback behavior under degraded feeds**  
  Covered in section 8 with feed degradation tiers, deterministic fallback sequences, and execution guard rules.

## 13) Out of scope

- final charting library selection and package-lock decisions
- bespoke indicator marketplace/plugins
- backend market-data infra implementation details beyond required payload contract
- non-terminal educational chart variants
