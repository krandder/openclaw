# WEBREDO-M4-18 Chart Correctness Spec (Axis Stability + Spot Jitter Control)

Task: T688  
Parent: T599 (META-4)  
Status: Execution-ready  
Revision: R2 (scope-locked + normative language tightened after review)  
Owner: coder

## 0) Acceptance criteria index (normative)

This spec provides explicit 1:1 coverage for WEBREDO-M4-18 acceptance requirements:
- **Deterministic axis behavior rules** -> Section 4 (acceptance mapping in Section 8)
- **Jitter suppression criteria** -> Section 5 (acceptance mapping in Section 8)
- **Reproducible fixture-based validation cases** -> Section 6 (acceptance mapping in Section 8)

## 0.1) Requirement language (normative)

The key words **MUST**, **MUST NOT**, **SHOULD**, and **MAY** are normative and indicate implementation obligations.

## 0.2) Change-scope guard (normative)

This task is **docs-only**. The required deliverable and review surface for T688 is:
- `docs/ops/futarchy-web-redo/meta4/chart-correctness-spec.md`

Any chart runtime, reducer, or unrelated runbook changes are out of scope for this task and MUST be split into separate tracked work.

## 1) Purpose

Define correctness requirements so the chart:
- keeps axes stable under normal data flow (no visual jumping from insignificant changes),
- suppresses misleading spot jitter without hiding meaningful movement,
- is validated with deterministic fixtures that reproduce identical outputs across runs.

This spec defines behavior contracts and test requirements. It does not define chart theming, animation polish, or backend market-data internals.

## 2) In scope and non-goals

In scope:
- deterministic axis-domain and tick-generation rules,
- axis update hysteresis and reflow guardrails,
- spot jitter suppression criteria for display values,
- fixture-driven validation cases and pass/fail contracts.

Out of scope:
- feed normalization internals,
- quote/execution math,
- final visual styling decisions.

## 3) Correctness principles

1. **Determinism first**: identical input event streams MUST produce byte-identical axis domains, ticks, and display spot values.
2. **Stability over twitchiness**: small/noisy moves MUST NOT cause axis reflow or spot flicker.
3. **Truth with explicit smoothing**: suppression is display-only; raw values remain authoritative for execution paths.
4. **Bounded lag**: smoothing MUST NOT introduce unbounded delay; meaningful moves MUST surface quickly.
5. **Fail closed on inconsistency**: if reducers violate deterministic contracts, chart state MUST be marked degraded and execution-linked affordances MUST be guarded.

## 4) Deterministic axis behavior rules

### 4.1 Axis calculation inputs

For each rendered frame, reducers consume:
- `seriesWindow`: visible points in viewport after timeframe aggregation,
- `spotNowRaw`: latest authoritative spot for marker/readout,
- `viewportPolicy`: min range, padding, and tick-count policy,
- `axisStatePrev`: prior committed axis state,
- `clockNowMs`.

Reducers MUST NOT read wall-clock randomness, locale defaults, or unstable float stringification to determine axis boundaries.

### 4.2 Deterministic Y-axis domain rule

Let `dataMin`, `dataMax` be min/max over `seriesWindow` (including required overlays for the pane).

Compute candidate domain:
1. `rawRange = max(dataMax - dataMin, minRangePolicy)`
2. `pad = max(rawRange * padRatio, minPadAbsolute)`
3. `candidateMin = floorToTick(dataMin - pad, tickQuantum)`
4. `candidateMax = ceilToTick(dataMax + pad, tickQuantum)`

Hard requirements:
- `tickQuantum` MUST come from a deterministic policy table keyed by instrument precision + timeframe.
- Rounding direction MUST be fixed (`floor` for min, `ceil` for max).
- Candidate domain MUST satisfy `candidateMax > candidateMin` and `candidateRange >= minRangePolicy`.

### 4.3 Axis stability (hysteresis) contract

To prevent reflow on noise, reducer MUST commit `candidate` only when at least one trigger is true:
- **Boundary breach**: visible value exceeds committed domain by `breachMargin`.
- **Range drift**: `|candidateRange - committedRange| / committedRange >= reflowPct`.
- **Viewport/timeframe change**: explicit user action requiring recompute.
- **Regime switch**: reconnect with new canonical snapshot requiring rebase.

If none trigger, reducer MUST preserve committed domain exactly.

Default policy values (configurable):
- `breachMargin = 0.15 * tickQuantum`,
- `reflowPct = 0.08`,
- `maxHoldMs = 30_000` (force recompute at least every 30s in live mode).

### 4.4 Axis commit cadence and atomicity

- Axis commits MUST occur at most once per render frame.
- Domain + tick set + formatter precision MUST commit atomically as one reducer output object.
- Partial commits (domain updated, ticks stale) MUST NOT occur.
- Crosshair/value mapping MUST resolve against the same committed state object.

### 4.5 Tick generation determinism

Tick generation MUST be deterministic from committed domain + policy:
- target tick count from discrete table (e.g., 5/7/9) by viewport-height band,
- ticks snapped to `tickQuantum` multiples,
- formatter precision derived from `tickQuantum` only.

Given same domain and viewport class, tick list and labels MUST be identical across runs.

### 4.6 X-axis stability rules

- Bucket boundaries MUST derive from canonical UTC timeframe grid.
- Incoming points MUST be assigned by deterministic floor-to-interval.
- Right-edge live offset MUST use fixed `rightPadBuckets` policy (no adaptive jitter).
- X-axis relayout MUST occur only on new bucket close, viewport change, or explicit historical jump.

### 4.7 Axis invariants (must always hold)

Reducer output is invalid unless all hold:
- `domainMin < domainMax`,
- `ticks[0] >= domainMin` and `ticks[last] <= domainMax`,
- ticks are strictly increasing and each tick is a multiple of `tickQuantum`,
- tick spacing is constant within a committed state,
- `spotNowRaw` projects to a finite Y pixel,
- if no commit trigger fired, next state MUST be byte-identical to previous committed axis state.

These invariants MUST be asserted in fixture tests and SHOULD be asserted via runtime debug checks.

Fail-closed runtime rule:
- if invariant validation fails in production runtime, chart must enter `degraded_data` correctness state, suppress execution-linked chart actions, and emit `chart_correctness_invariant_failed` with reducer snapshot digest.

## 5) Jitter suppression criteria

### 5.1 Definitions

- **Raw spot**: authoritative value from normalized feed (`spotNowRaw`).
- **Display spot**: marker/readout value after suppression reducer.
- **Micro-jitter**: alternating raw changes within a small absolute/relative band that are not meaningful moves.

Suppression affects display only; raw spot MUST remain available for execution and audit paths.

### 5.2 Deadband + hold algorithm (display layer)

At each update:
1. `delta = rawSpot - displaySpotPrev`
2. `absBand = max(minTickDisplay, rawSpot * jitterBps / 10_000)`
3. If `|delta| < absBand` and no breakout condition, keep prior display spot.
4. If `|delta| >= absBand`, advance display toward raw with deterministic mode:
   - full-step commit (default low-frequency mode), or
   - bounded ramp `step = clamp(delta, -maxStepPerUpdate, +maxStepPerUpdate)` in high-frequency mode.

Default policy values:
- `jitterBps = 2` (0.02%),
- `minTickDisplay = instrumentTickSize`,
- `maxStepPerUpdate = 4 * instrumentTickSize` (ramp mode only).

### 5.3 Breakout bypass (never hide meaningful moves)

Suppression MUST be bypassed and display spot MUST update immediately when any is true:
- `|delta| >= breakoutBps` (default 10 bps),
- price crosses a committed Y-axis tick boundary by at least `tickQuantum`,
- update flagged as regime event (`snapshotRef` rollover, reopen, halt-resume).

### 5.4 Temporal guardrails

- `maxDisplayLagMs`: display spot MUST converge to raw within bounded time under continued micro-jitter (default 800ms).
- `staleFreezeMs`: if no raw updates, display spot MUST remain unchanged and freshness policy applies.
- On reconnect/replay, suppression reducer MUST reset from first authoritative snapshot value.

### 5.5 Direction/color flicker rules

- Directional state (up/down/flat) MUST use display transitions, not raw micro-flips.
- Minimum direction hold window MUST be 200ms.
- If raw alternates within deadband, direction MUST remain `flat`.

### 5.6 Jitter suppression quality criteria

Over fixture playback, correctness requires:
- **No false motion**: deadband-contained alternation produces <=1 display value change per 10 updates.
- **Breakout immediacy**: breakout updates in same reducer step as trigger event.
- **Bounded convergence**: when raw settles, display converges within `maxDisplayLagMs`.
- **Monotone catch-up (ramp mode)**: while converging to fixed raw, error sign (`raw-display`) MUST NOT flip.

These criteria MUST be measured as assertion metrics in fixture runs.

## 6) Reproducible fixture-based validation cases

“Fixture-based” means inputs + expected outputs are checked into source control and replayed unchanged in CI.

### 6.1 Fixture file contract

Fixtures MUST use stable paths:
- `tests/fixtures/chart-correctness/<fixtureId>/input.json`
- `tests/fixtures/chart-correctness/<fixtureId>/expected.json`
- `tests/fixtures/chart-correctness/<fixtureId>/meta.json`

`fixtureId` format MUST be one of: `AXIS-###`, `SPOT-###`, `INT-###`.

`meta.json` MUST include:
- `fixtureId`,
- `specVersion`,
- `generatorVersion`,
- `policyHash` (sha256 of canonicalized policy),
- `inputHash` (sha256 of canonicalized input),
- `expectedHash` (sha256 of canonicalized expected).

Any fixture change that modifies input/expected hashes MUST include regenerated `meta.json` in the same change.

### 6.2 Canonical input/expected schema

`input.json` MUST include:
- `fixtureId`, `marketId`, `timeframe`, `instrumentTickSize`,
- explicit deterministic `policy` object,
- ordered `events[]` with gapless increasing `seq`, monotone `eventTimeMs` and `receivedAtMs`, and payload fields (`seriesWindowDelta`, `spotNowRaw`, `snapshotRef`, optional control flags).

`expected.json` MUST include:
- `expectedAxisStates[]` (domain, ticks, precision, `commitReason`, `commitSeq`),
- `expectedDisplaySpots[]` (seq/time/value/direction),
- `expectedFlags[]`,
- `expectedCounters`,
- `expectedDigest` (sha256 of canonicalized reducer-output stream).

Schema invariants:
- all policy fields explicit (no omitted defaults),
- numeric representation consistent across all fixtures,
- no environment-dependent fields.

### 6.3 Required deterministic cases

The following fixture families MUST exist:
1. **AXIS-001 steady noise no reflow**
2. **AXIS-002 single boundary breach**
3. **AXIS-003 oscillation near edge**
4. **AXIS-004 timeframe switch rebase**
5. **SPOT-001 micro-jitter suppression**
6. **SPOT-002 breakout passthrough**
7. **SPOT-003 reconnect reset**
8. **INT-001 replay determinism**

### 6.3.1 Canonical numeric vectors (literal fixtures)

At least two literal vectors MUST be committed with exact expected payloads:

**VECTOR-A (axis hold, no reflow):**
- `instrumentTickSize=0.01`, `tickQuantum=0.05`, `minRangePolicy=0.50`, `padRatio=0.10`
- initial visible min/max `99.90 / 100.10`
- expected initial domain `99.80 .. 100.20`
- next 20 events in `[99.96, 100.04]`
- expected: `axisCommitCount=1`, domain and ticks unchanged

**VECTOR-B (jitter then breakout):**
- `displaySpot0=100.00`, `jitterBps=2`, `breakoutBps=10`, `minTickDisplay=0.01`
- events: `100.01, 99.99, 100.01, 99.99, 100.15`
- expected display: `100.00, 100.00, 100.00, 100.00, 100.15`
- expected flags: first four `jitterSuppressed=true`, final `breakoutBypass=true`

These SHOULD be committed as `AXIS-010` and `SPOT-010` unless IDs are reserved.

### 6.4 Fixture runner reproducibility contract

Runner requirements:
- fixed env (`TZ=UTC`, fixed locale, deterministic formatting),
- canonical JSON serializer (sorted keys, UTF-8, normalized numeric representation),
- replay count >= 3 per fixture in one CI job,
- digest rule: compute `sha256(canonical reducer-output stream)` and match `expectedDigest`.

A fixture passes only when all replay digests match expected and each other.

### 6.5 Pass/fail criteria

Run MUST fail if any occur:
- axis domain/ticks differ from expected,
- axis commit count exceeds fixture bounds,
- display spot sequence diverges,
- breakout delayed beyond one update step,
- display lag exceeds `maxDisplayLagMs`,
- replay digests differ,
- hash mismatch against `meta.json`.

### 6.6 CI gate and change control

- PRs touching axis/jitter reducers MUST run chart-correctness fixtures.
- PRs changing fixture outputs MUST include updated expected snapshots and meta hashes.
- PRs MUST include a short explanation of why expected output changed.
- Silent fixture regeneration (hash drift without explanation) MUST NOT be accepted.

## 7) Telemetry and observability requirements

Minimum events:
- `chart_axis_commit`,
- `chart_axis_reflow_suppressed`,
- `chart_spot_jitter_suppressed`,
- `chart_spot_breakout_bypass`,
- `chart_correctness_fixture_failed`.

Required dimensions:
- `marketId`, `timeframe`, `snapshotRef`,
- `axisRange`, `axisCommitReason`, `axisCommitCount`,
- `rawSpot`, `displaySpot`, `delta`, `deadband`, `displayLagMs`,
- `fixtureId` + mismatch summary for test failures.

## 8) Acceptance mapping for WEBREDO-M4-18

- **Deterministic axis behavior rules**  
  Covered in Section 4 via canonical domain math, hysteresis triggers, commit atomicity, and deterministic X/Y/tick policy.

- **Jitter suppression criteria**  
  Covered in Section 5 via deadband/hold algorithm, breakout bypass, lag bounds, and anti-flicker direction rules.

- **Reproducible fixture-based validation cases**  
  Covered in Section 6 via fixture schema, required deterministic cases, reproducibility contract, and CI pass/fail gates.

## 9) Out of scope

- chart library package selection,
- advanced signal-processing indicators beyond required suppression,
- backend market-data SLA negotiations,
- visual design token decisions not tied to correctness behavior.
