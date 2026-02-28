# WEBREDO-M4-04 — High-Performance Chart Stack Integration Spec (candles + depth overlays)

Task: T674  
Parent: T599 (META-4)  
Status: Draft for review  
Date: 2026-02-28  
Owner: coder

## 1) Objective

Specify a high-performance market terminal chart stack integrating:
- candle series (OHLCV),
- depth overlays (bid/ask liquidity bands and cumulative depth),
- shared interaction model (zoom, pan, crosshair, selection).

Goals:
- preserve smooth rendering at high update rates,
- maintain deterministic synchronization between candles and overlays,
- degrade safely when one or more feeds are stale or unavailable.

Non-goals:
- replacing upstream feed providers,
- defining exchange matching logic,
- introducing non-terminal chart modes.

---

## 2) Render performance budgets and sampling strategy (required)

### 2.1 Frame and latency budgets

Runtime targets (desktop baseline):
- chart interaction frame budget: `<= 16.7ms` (60 FPS target)
- steady-state render frame: `<= 12ms` average
- p95 render frame under live updates: `<= 20ms`
- first chart paint after view open: `<= 700ms`
- incremental candle update application: `<= 4ms`
- incremental depth overlay update: `<= 6ms`

Mobile fallback targets:
- p95 render frame under live updates: `<= 28ms`
- first chart paint: `<= 1000ms`

### 2.2 Data volume envelopes

- visible candle points per panel: soft cap `2,000`, hard cap `5,000`
- visible depth points per side (bid/ask): soft cap `400`, hard cap `1,200`
- rolling update queue: max `2,500` events before compaction/backpressure mode

### 2.3 Sampling strategy

#### Candle sampling

- Use resolution-aware downsampling by viewport width (pixel-bucket strategy).
- Preserve OHLC invariants per bucket:
  - open = first trade,
  - high = max,
  - low = min,
  - close = last trade,
  - volume = sum.
- Do not drop terminal close value for latest in-progress candle.

#### Depth sampling

- Aggregate depth levels into adaptive bins by zoom scale.
- Maintain monotonic cumulative depth curve per side.
- Preserve best bid/ask levels unaggregated for top-of-book fidelity.

### 2.4 Update scheduling

- Batch feed events on animation frame boundary (`requestAnimationFrame`).
- Coalesce redundant updates for same timestamp/price level within one frame.
- Use priority order:
  1. viewport/crosshair interaction,
  2. latest candle close/open state,
  3. best bid/ask depth,
  4. non-visible historical points.

### 2.5 Backpressure behavior

When feed throughput exceeds budget:
- enter `COMPACT_UPDATES` mode,
- compact intermediate depth deltas to latest-by-level snapshot,
- compact candle ticks to latest OHLCV bucket state,
- emit telemetry event `chart_backpressure_activated`.

---

## 3) Overlay synchronization rules (required)

### 3.1 Shared time and scale domain

- Candles and depth overlays must bind to the same x-domain clock source.
- Depth overlays anchor to nearest candle interval boundary for consistent cursor readout.
- Y-axis mapping must remain deterministic: candle price axis is canonical; depth overlays project into same price scale.

### 3.2 Crosshair and hover synchronization

- Crosshair movement updates all visible layers in a single transaction.
- Tooltip timestamp/value set must be derived from one coherent snapshot ID.
- If exact timestamp absent in one layer, use nearest-left interpolation and label as interpolated.

### 3.3 Zoom and pan rules

- Zoom/pan transforms apply atomically to candles + overlays.
- No layer may lag by more than one frame from transform commit.
- If overlay cannot keep up, freeze overlay and show `overlay_sync_pending` marker until catch-up.

### 3.4 Feed timestamp reconciliation

- Normalize incoming feed timestamps to UTC ms.
- Reject out-of-order updates older than current committed watermark minus tolerance (`2s`).
- Maintain per-layer watermark and global chart watermark.
- Commit frame only when watermark consistency condition passes:
  - `abs(candleWatermark - depthWatermark) <= 1500ms` OR
  - degraded sync mode active (see Section 4).

### 3.5 Deterministic merge order

Within one render transaction:
1. apply candle deltas,
2. apply best bid/ask depth deltas,
3. recompute cumulative depth overlays,
4. publish tooltip/crosshair snapshot.

This order is mandatory to avoid transient price/depth mismatch.

---

## 4) Fallback behavior under degraded feeds (required)

### 4.1 Degraded mode states

Chart stack feed health states:
- `HEALTHY`
- `STALE`
- `DEGRADED`
- `PARTIAL_FEED`
- `UNAVAILABLE`

### 4.2 Trigger conditions

- `STALE`: no update within `> 5s` but `<= 20s`
- `DEGRADED`: update latency or error rate above threshold for `>= 30s`
- `PARTIAL_FEED`: candle or depth feed missing while the other remains healthy
- `UNAVAILABLE`: both feeds missing or non-decodable

### 4.3 Fallback rendering rules

#### Partial feed (candles healthy, depth degraded/unavailable)
- Keep candle rendering live.
- Freeze last known depth overlay with stale watermark.
- Disable depth-dependent interaction hints.

#### Partial feed (depth healthy, candles degraded/unavailable)
- Keep depth overlays live.
- Freeze candle panel at last valid interval.
- Show explicit non-tradable warning if trading logic depends on candle confirmation.

#### Full degraded
- Reduce update cadence to fixed interval (1Hz) for stability.
- Disable high-cost visuals (gradient fills, heavy shadows, optional indicators).
- Preserve core axes, crosshair, and last known values.

#### Unavailable
- Show terminal fallback panel with retry CTA and last successful snapshot metadata.
- Keep static historical cache view if available.

### 4.4 User trust and messaging constraints

- Never present frozen data as live.
- Every stale/frozen layer must include “as of” timestamp.
- Disable execution shortcuts if chart-derived confirmation is stale beyond threshold.

### 4.5 Recovery rules

- Require two consecutive healthy feed intervals before clearing degraded badge.
- Rehydrate overlays from fresh snapshot before resuming live deltas.
- Log `chart_feed_recovered` with downtime duration and skipped update counts.

---

## 5) Telemetry and diagnostics

Required events:
- `chart_frame_budget_exceeded`
- `chart_sampling_applied`
- `chart_overlay_sync_lag`
- `chart_backpressure_activated`
- `chart_feed_state_changed`
- `chart_feed_recovered`

Required diagnostic fields:
- marketId
- timeframe
- visiblePointCountCandles
- visiblePointCountDepth
- frameDurationMs
- feedState
- candleWatermark
- depthWatermark
- snapshotId

---

## 6) Validation scenarios

1. High update throughput:
   - frame budgets hold with compaction mode activation.
2. Rapid zoom/pan:
   - overlays remain synchronized with candles (max one-frame lag).
3. Depth feed degraded only:
   - candles live, depth frozen + stale watermark.
4. Candle feed degraded only:
   - depth live, candle stale fallback visible.
5. Full recovery:
   - degraded badges clear only after consecutive healthy intervals and full resync.

---

## 7) Acceptance mapping

- **Render performance budgets and sampling strategy** → Section 2 defines frame budgets, data envelopes, sampling, and backpressure handling.
- **Overlay synchronization rules** → Section 3 defines shared domains, transactional sync behavior, and deterministic merge order.
- **Fallback behavior under degraded feeds** → Section 4 defines degraded states, triggers, fallback rendering, and recovery behavior.
