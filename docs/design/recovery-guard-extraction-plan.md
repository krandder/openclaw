# Recovery Guard: Pure Logic Extraction Plan

## Current State

The recovery subsystem is 5 scripts totaling ~1,400 LOC:

| File | LOC | Role |
|------|-----|------|
| `recovery_guard.py` | 494 | Circuit breaker engine (CLOSED/OPEN/HALF_OPEN) |
| `recovery_detectors.py` | 189 | Detector primitives + incident taxonomy |
| `recovery_override.py` | 290 | Operator override command surface |
| `recovery_audit_sink.py` | 213 | Fail-closed dual-sink audit writer |
| `rollback_trigger.py` | 227 | Rollback evaluator (retrigger/new-detector/double-open) |

`recovery_detectors.py` is already clean — pure dataclasses and classes with no I/O. No changes needed.

The other 4 scripts are I/O-heavy CLI tools that call each other via `subprocess.run()`. They don't need extraction — they're orchestration code, not business logic.

**The target is `recovery_guard.py`** — the circuit breaker engine. It's safety-critical (controls whether automated restarts happen) and has zero test coverage.

## What recovery_guard.py Does

Three main operations, each following the same pattern: **load state → pure logic → save state**.

### `decide(cfg, ts)` — "Am I allowed to take this recovery action?"

```
1. Load state from JSON file
2. Get or create action-class state (e.g., "gateway-restart")
3. Prune expired entries from attempts/successes/failures windows
4. Check OPEN→HALF_OPEN transition (cooldown expired?)
5. Check CLOSED→OPEN transition (failure/attempt thresholds breached?)
6. Evaluate decision:
   a. Safe mode active + execution-affecting → BLOCKED
   b. Circuit OPEN → BLOCKED
   c. Cooldown active → BLOCKED
   d. HALF_OPEN with active probe → BLOCKED
   e. Retry budget exhausted → BLOCKED (transitions to OPEN)
   f. Otherwise → ALLOWED (record attempt, set cooldown, mark probe if HALF_OPEN)
7. Save state to JSON file
8. Return decision dict
```

### `record(cfg, result, ts)` — "The action succeeded/failed, update the breaker"

```
1. Load state from JSON file
2. Get or create action-class state
3. Prune expired entries
4. If success:
   a. Append to successes list
   b. If HALF_OPEN → transition to CLOSED (probe succeeded)
5. If failure:
   a. Append to failures list
   b. If HALF_OPEN → transition to OPEN (probe failed)
   c. Else check thresholds → maybe transition to OPEN
6. Save state to JSON file
7. Return result dict
```

### `_status(cfg, ts)` — "What's the current breaker state?"

```
1. Load state from JSON file
2. Get or create action-class state
3. Prune, check OPEN→HALF_OPEN transition
4. Compute summary (attempts count, failures count, success rate)
5. Save state to JSON file (normalizes on read)
6. Return status dict
```

### `reset(cfg)` and `set_safe_mode(state_file, active, reason, ts)` — simple state mutations.

## The Problem

Every function mixes:
- **Pure logic** (threshold evaluation, state transitions, window pruning)
- **File I/O** (`_load_state()`, `_save_state()`)
- **Clock access** (`time.time()`)

This means you can't test "does the breaker open after 3 failures in 15 minutes?" without creating a temp file and managing cleanup. The logic is correct but unverified.

## The Extraction

### New file: `scripts/recovery_guard_core.py`

Contains all pure functions — given a state dict, config, and timestamp, returns a new state dict and a decision. No file reads, no file writes, no `time.time()`.

### What moves to core

```python
# ── State constructors (already pure) ──
def default_state() -> dict                    # lines 54-64
def default_action_state() -> dict             # lines 68-79

# ── Window management (already pure) ──
def prune(values: list[int], now: int, window_sec: int) -> list[int]    # line 117-119
def normalize(st: dict, cfg: GuardConfig, now: int) -> None             # lines 123-130

# ── Threshold evaluation (already pure) ──
def summary(st: dict, cfg: GuardConfig, now: int) -> dict               # lines 134-143
def threshold_open_reason(st: dict, cfg: GuardConfig, now: int) -> str | None  # lines 147-160
def set_open(st: dict, now: int, cfg: GuardConfig, reason: str) -> None        # lines 164-168
def safe_mode_active(state: dict) -> bool                                       # lines 172-174

# ── Core operations (extracted from decide/record/status/reset) ──
def evaluate_decision(state: dict, cfg: GuardConfig, now: int) -> tuple[dict, dict]
    """Pure decision logic. Returns (new_state, decision_dict)."""

def apply_outcome(state: dict, cfg: GuardConfig, result: str, now: int) -> tuple[dict, dict]
    """Pure outcome recording. Returns (new_state, result_dict)."""

def compute_status(state: dict, cfg: GuardConfig, now: int) -> tuple[dict, dict]
    """Pure status computation. Returns (new_state, status_dict)."""

def apply_reset(state: dict, cfg: GuardConfig) -> tuple[dict, dict]
    """Pure reset. Returns (new_state, result_dict)."""

def apply_safe_mode(state: dict, active: bool, reason: str | None, now: int) -> tuple[dict, dict]
    """Pure safe mode toggle. Returns (new_state, result_dict)."""
```

`GuardConfig` (the dataclass) also moves to core — it's already pure.

### What stays in `recovery_guard.py`

```python
# I/O
def _load_state(path: str) -> dict        # unchanged
def _save_state(path: str, data: dict)     # unchanged
def _now(ts: int | None) -> int            # unchanged

# Wrappers (thin I/O shell around core functions)
def decide(cfg, ts) -> dict:
    now = _now(ts)
    state = _load_state(cfg.state_file)
    new_state, decision = core.evaluate_decision(state, cfg, now)
    _save_state(cfg.state_file, new_state)
    return decision

def record(cfg, result, ts) -> dict:
    now = _now(ts)
    state = _load_state(cfg.state_file)
    new_state, result_dict = core.apply_outcome(state, cfg, result, now)
    _save_state(cfg.state_file, new_state)
    return result_dict

# ... same pattern for _status, reset, set_safe_mode

# CLI (unchanged)
def parse_args() -> argparse.Namespace
def _cfg_from_args(args) -> GuardConfig
def main() -> int
```

The CLI interface, argument parsing, and subprocess behavior are completely unchanged. The watchdog and override scripts continue to call `python3 recovery_guard.py decide ...` exactly as before.

## Detailed Function Extraction

### `evaluate_decision(state, cfg, now)` — extracted from `decide()`

Current `decide()` (lines 214-309) does load → logic → save. We extract the logic:

```python
def evaluate_decision(state: dict, cfg: GuardConfig, now: int) -> tuple[dict, dict]:
    """Evaluate whether a recovery action is allowed.

    Args:
        state: Full guard state dict (with "actions" and "safeMode" keys)
        cfg: Guard configuration for this action class
        now: Current unix timestamp

    Returns:
        (new_state, decision) where decision has keys:
            ok: True
            actionClass: str
            now: int
            allow: bool
            reason: str
            stateBefore: str
            stateAfter: str
            openUntil: int
            cooldownUntil: int
            safeModeActive: bool
            executionAffecting: bool
            attemptsWindow: int
            failuresWindow: int
            successRateWindow: float
    """
    import copy
    state = copy.deepcopy(state)  # never mutate input

    st = state["actions"].get(cfg.action_class) or default_action_state()
    normalize(st, cfg, now)
    before = st["state"]

    # OPEN → HALF_OPEN transition (cooldown expired)
    if st["state"] == "OPEN" and now >= st["openUntil"]:
        st["state"] = "HALF_OPEN"
        st["halfOpenProbeActive"] = False

    # CLOSED → OPEN transition (thresholds breached)
    threshold_reason = threshold_open_reason(st, cfg, now)
    if st["state"] == "CLOSED" and threshold_reason:
        set_open(st, now, cfg, threshold_reason)

    stats = summary(st, cfg, now)

    # Decision cascade
    if safe_mode_active(state) and cfg.execution_affecting:
        decision_fields = {"allow": False, "reason": "safe_mode_active"}
    elif st["state"] == "OPEN" and now < st["openUntil"]:
        decision_fields = {"allow": False, "reason": "breaker_open"}
    elif now < st["cooldownUntil"]:
        decision_fields = {"allow": False, "reason": "cooldown_active"}
    elif st["state"] == "HALF_OPEN" and st["halfOpenProbeActive"]:
        decision_fields = {"allow": False, "reason": "half_open_probe_consumed"}
    elif stats["attemptsWindow"] >= cfg.retry_budget:
        set_open(st, now, cfg, "retry_budget_exhausted")
        decision_fields = {"allow": False, "reason": "retry_budget_exhausted"}
    else:
        # ALLOWED — record attempt, set cooldown, mark probe
        st["attempts"].append(now)
        st["cooldownUntil"] = now + max(0, cfg.cooldown_sec)
        if st["state"] == "HALF_OPEN":
            st["halfOpenProbeActive"] = True
        st["lastReason"] = "allowed"
        decision_fields = {"allow": True, "reason": "allowed"}
        stats = summary(st, cfg, now)  # refresh after appending attempt

    state["actions"][cfg.action_class] = st
    state["updatedAt"] = now

    decision = {
        "ok": True,
        "actionClass": cfg.action_class,
        "now": now,
        "safeModeActive": safe_mode_active(state),
        "executionAffecting": cfg.execution_affecting,
        "stateBefore": before,
        "stateAfter": st["state"],
        "openUntil": st["openUntil"],
        "cooldownUntil": st["cooldownUntil"],
        **stats,
        **decision_fields,
    }

    return state, decision
```

### `apply_outcome(state, cfg, result, now)` — extracted from `record()`

```python
def apply_outcome(state: dict, cfg: GuardConfig, result: str, now: int) -> tuple[dict, dict]:
    """Record whether a recovery action succeeded or failed.

    Args:
        state: Full guard state dict
        cfg: Guard configuration
        result: "success" or "failure"
        now: Current unix timestamp

    Returns:
        (new_state, result_dict)
    """
    import copy
    state = copy.deepcopy(state)

    st = state["actions"].get(cfg.action_class) or default_action_state()
    normalize(st, cfg, now)
    before = st["state"]

    if result == "success":
        st["successes"].append(now)
        st["lastResult"] = "success"
        if st["state"] == "HALF_OPEN":
            st["state"] = "CLOSED"
            st["halfOpenProbeActive"] = False
    else:
        st["failures"].append(now)
        st["lastResult"] = "failure"
        if st["state"] == "HALF_OPEN":
            set_open(st, now, cfg, "half_open_probe_failure")
        else:
            reason = threshold_open_reason(st, cfg, now)
            if reason:
                set_open(st, now, cfg, reason)

    state["actions"][cfg.action_class] = st
    state["updatedAt"] = now

    result_dict = {
        "ok": True,
        "actionClass": cfg.action_class,
        "now": now,
        "result": result,
        "stateBefore": before,
        "stateAfter": st["state"],
        "openUntil": st["openUntil"],
        "cooldownUntil": st["cooldownUntil"],
        "safeModeActive": safe_mode_active(state),
        **summary(st, cfg, now),
    }

    return state, result_dict
```

## Test Plan

### File: `tests/test_recovery_guard_core.py`

All tests use `node:test`-equivalent Python (`unittest` or plain `assert`). No filesystem, no mocking, no setup/teardown.

### Test 1: Default state is CLOSED, action allowed

```python
def test_closed_allows_first_action():
    state = default_state()
    cfg = make_cfg(action_class="gateway-restart")
    new_state, decision = evaluate_decision(state, cfg, now=1000)
    assert decision["allow"] is True
    assert decision["reason"] == "allowed"
    assert decision["stateBefore"] == "CLOSED"
    assert decision["stateAfter"] == "CLOSED"
```

### Test 2: Cooldown blocks rapid retries

```python
def test_cooldown_blocks_second_attempt():
    state = default_state()
    cfg = make_cfg(cooldown_sec=60)

    state, d1 = evaluate_decision(state, cfg, now=1000)
    assert d1["allow"] is True

    # 30 seconds later — within cooldown
    _, d2 = evaluate_decision(state, cfg, now=1030)
    assert d2["allow"] is False
    assert d2["reason"] == "cooldown_active"
```

### Test 3: Cooldown expires, action allowed again

```python
def test_cooldown_expires():
    state = default_state()
    cfg = make_cfg(cooldown_sec=60)

    state, _ = evaluate_decision(state, cfg, now=1000)
    _, d2 = evaluate_decision(state, cfg, now=1061)
    assert d2["allow"] is True
```

### Test 4: Failure threshold opens the breaker

```python
def test_failure_threshold_opens_breaker():
    state = default_state()
    cfg = make_cfg(failure_threshold=3, failure_window_sec=900, open_sec=1200)

    # Record 3 failures
    state, _ = apply_outcome(state, cfg, "failure", now=100)
    state, _ = apply_outcome(state, cfg, "failure", now=200)
    state, r3 = apply_outcome(state, cfg, "failure", now=300)

    assert r3["stateAfter"] == "OPEN"

    # Next decide should be blocked
    _, decision = evaluate_decision(state, cfg, now=400)
    assert decision["allow"] is False
    assert decision["reason"] == "breaker_open"
```

### Test 5: OPEN transitions to HALF_OPEN after cooldown expires

```python
def test_open_to_half_open():
    state = default_state()
    cfg = make_cfg(failure_threshold=2, open_sec=600)

    state, _ = apply_outcome(state, cfg, "failure", now=100)
    state, _ = apply_outcome(state, cfg, "failure", now=200)
    # Breaker is now OPEN with openUntil=200+600=800

    # At t=900, cooldown expired → transitions to HALF_OPEN
    _, decision = evaluate_decision(state, cfg, now=900)
    assert decision["allow"] is True
    assert decision["stateAfter"] == "HALF_OPEN"
```

### Test 6: HALF_OPEN allows exactly one probe

```python
def test_half_open_single_probe():
    state = default_state()
    cfg = make_cfg(failure_threshold=2, open_sec=600)

    state, _ = apply_outcome(state, cfg, "failure", now=100)
    state, _ = apply_outcome(state, cfg, "failure", now=200)

    # First call at t=900 → probe allowed
    state, d1 = evaluate_decision(state, cfg, now=900)
    assert d1["allow"] is True

    # Second call → probe consumed
    _, d2 = evaluate_decision(state, cfg, now=901)
    assert d2["allow"] is False
    assert d2["reason"] == "half_open_probe_consumed"
```

### Test 7: Successful probe closes the circuit

```python
def test_successful_probe_closes_circuit():
    state = default_state()
    cfg = make_cfg(failure_threshold=2, open_sec=600)

    # Open the breaker
    state, _ = apply_outcome(state, cfg, "failure", now=100)
    state, _ = apply_outcome(state, cfg, "failure", now=200)

    # Transition to HALF_OPEN and allow probe
    state, _ = evaluate_decision(state, cfg, now=900)

    # Record success
    state, result = apply_outcome(state, cfg, "success", now=910)
    assert result["stateAfter"] == "CLOSED"

    # Now decide should allow again
    _, decision = evaluate_decision(state, cfg, now=920)
    assert decision["allow"] is True
```

### Test 8: Failed probe re-opens the circuit

```python
def test_failed_probe_reopens():
    state = default_state()
    cfg = make_cfg(failure_threshold=2, open_sec=600)

    state, _ = apply_outcome(state, cfg, "failure", now=100)
    state, _ = apply_outcome(state, cfg, "failure", now=200)
    state, _ = evaluate_decision(state, cfg, now=900)  # probe

    state, result = apply_outcome(state, cfg, "failure", now=910)
    assert result["stateAfter"] == "OPEN"
    assert result["openUntil"] == 910 + 600
```

### Test 9: Retry budget exhaustion

```python
def test_retry_budget_exhaustion():
    state = default_state()
    cfg = make_cfg(retry_budget=3, cooldown_sec=0)

    state, d1 = evaluate_decision(state, cfg, now=100)
    assert d1["allow"] is True
    state, d2 = evaluate_decision(state, cfg, now=200)
    assert d2["allow"] is True
    state, d3 = evaluate_decision(state, cfg, now=300)
    assert d3["allow"] is True

    # 4th attempt — budget exhausted
    _, d4 = evaluate_decision(state, cfg, now=400)
    assert d4["allow"] is False
    assert d4["reason"] == "retry_budget_exhausted"
```

### Test 10: Safe mode blocks execution-affecting actions

```python
def test_safe_mode_blocks_execution_affecting():
    state = default_state()
    state, _ = apply_safe_mode(state, active=True, reason="operator pause", now=500)

    cfg = make_cfg(action_class="gateway-restart", execution_affecting=True)
    _, decision = evaluate_decision(state, cfg, now=600)
    assert decision["allow"] is False
    assert decision["reason"] == "safe_mode_active"
```

### Test 11: Safe mode does NOT block non-execution-affecting actions

```python
def test_safe_mode_allows_non_execution_affecting():
    state = default_state()
    state, _ = apply_safe_mode(state, active=True, reason="operator pause", now=500)

    cfg = make_cfg(action_class="exporter-restart", execution_affecting=False)
    _, decision = evaluate_decision(state, cfg, now=600)
    assert decision["allow"] is True
```

### Test 12: Old failures outside window are pruned

```python
def test_old_failures_pruned():
    state = default_state()
    cfg = make_cfg(failure_threshold=3, failure_window_sec=600)

    # 3 failures, but all >600 seconds ago
    state, _ = apply_outcome(state, cfg, "failure", now=100)
    state, _ = apply_outcome(state, cfg, "failure", now=200)
    state, _ = apply_outcome(state, cfg, "failure", now=300)

    # At t=1000, all failures are >600 sec old → pruned
    _, decision = evaluate_decision(state, cfg, now=1000)
    assert decision["allow"] is True  # breaker stays CLOSED
```

### Test 13: Success rate threshold opens breaker

```python
def test_low_success_rate_opens():
    state = default_state()
    cfg = make_cfg(attempt_threshold=4, min_success_rate=0.5, attempt_window_sec=900)

    # 4 attempts: 1 success, 3 failures → 25% success rate
    state, _ = evaluate_decision(state, cfg, now=100)  # attempt 1
    state, _ = apply_outcome(state, cfg, "success", now=110)
    state, _ = evaluate_decision(state, cfg, now=200)  # attempt 2
    state, _ = apply_outcome(state, cfg, "failure", now=210)
    state, _ = evaluate_decision(state, cfg, now=300)  # attempt 3
    state, _ = apply_outcome(state, cfg, "failure", now=310)
    state, _ = evaluate_decision(state, cfg, now=400)  # attempt 4
    state, _ = apply_outcome(state, cfg, "failure", now=410)

    # 5th decide: threshold crossed with low success rate
    _, decision = evaluate_decision(state, cfg, now=500)
    assert decision["allow"] is False
    assert decision["reason"] in ("threshold_success_rate", "breaker_open")
```

### Test 14: Reset clears everything

```python
def test_reset_clears_state():
    state = default_state()
    cfg = make_cfg()

    # Get into OPEN state
    state, _ = apply_outcome(state, cfg, "failure", now=100)
    state, _ = apply_outcome(state, cfg, "failure", now=200)

    # Reset
    state, result = apply_reset(state, cfg)
    assert result["reset"] is True

    # Should be back to CLOSED, action allowed
    _, decision = evaluate_decision(state, cfg, now=300)
    assert decision["allow"] is True
```

### Test 15: Multiple action classes are independent

```python
def test_independent_action_classes():
    state = default_state()
    cfg_gw = make_cfg(action_class="gateway-restart", failure_threshold=2)
    cfg_ex = make_cfg(action_class="executor-restart", failure_threshold=2)

    # Open gateway breaker
    state, _ = apply_outcome(state, cfg_gw, "failure", now=100)
    state, _ = apply_outcome(state, cfg_gw, "failure", now=200)

    # Gateway blocked
    _, d_gw = evaluate_decision(state, cfg_gw, now=300)
    assert d_gw["allow"] is False

    # Executor still works
    _, d_ex = evaluate_decision(state, cfg_ex, now=300)
    assert d_ex["allow"] is True
```

### Test helper

```python
def make_cfg(
    action_class: str = "gateway-restart",
    cooldown_sec: int = 0,
    retry_budget: int = 10,
    open_sec: int = 600,
    failure_threshold: int = 2,
    failure_window_sec: int = 900,
    attempt_threshold: int = 10,
    attempt_window_sec: int = 1800,
    min_success_rate: float = 0.5,
    execution_affecting: bool = True,
) -> GuardConfig:
    return GuardConfig(
        action_class=action_class,
        state_file="",  # not used by core
        cooldown_sec=cooldown_sec,
        retry_budget=retry_budget,
        open_sec=open_sec,
        failure_threshold=failure_threshold,
        failure_window_sec=failure_window_sec,
        attempt_threshold=attempt_threshold,
        attempt_window_sec=attempt_window_sec,
        min_success_rate=min_success_rate,
        execution_affecting=execution_affecting,
    )
```

## Implementation Steps

### Step 1: Create `scripts/recovery_guard_core.py`

Move the following from `recovery_guard.py`:

| Function | Lines | Notes |
|----------|-------|-------|
| `GuardConfig` (dataclass) | 33-45 | Move as-is. `state_file` field stays (used by wrapper) |
| `EXECUTION_AFFECTING_CLASSES` | 25-30 | Move as-is |
| `DEFAULT_*` constants | 22-24 | Move as-is |
| `_default_state()` | 54-64 | Rename to `default_state()` (public API) |
| `_default_action_state()` | 68-79 | Rename to `default_action_state()` |
| `_prune()` | 117-119 | Rename to `prune()` |
| `_normalize()` | 123-130 | Rename to `normalize()` |
| `_summary()` | 134-143 | Rename to `summary()` |
| `_threshold_open_reason()` | 147-160 | Rename to `threshold_open_reason()` |
| `_set_open()` | 164-168 | Rename to `set_open()` |
| `_safe_mode_active()` | 172-174 | Rename to `safe_mode_active()` |

New functions (extracted from `decide`, `record`, `_status`, `reset`, `set_safe_mode`):

| Function | Extracted from | Logic lines |
|----------|---------------|-------------|
| `evaluate_decision(state, cfg, now)` | `decide()` | 218-297 |
| `apply_outcome(state, cfg, result, now)` | `record()` | 319-351 |
| `compute_status(state, cfg, now)` | `_status()` | 182-209 |
| `apply_reset(state, cfg)` | `reset()` | 357-361 |
| `apply_safe_mode(state, active, reason, now)` | `set_safe_mode()` | 366-380 |

Total: ~200 LOC of pure logic, plus the dataclass and constants.

### Step 2: Update `recovery_guard.py` to import from core

Replace the moved functions with imports. The public functions (`decide`, `record`, `_status`, `reset`, `set_safe_mode`) become thin wrappers:

```python
from recovery_guard_core import (
    GuardConfig, evaluate_decision, apply_outcome, compute_status,
    apply_reset, apply_safe_mode, safe_mode_active,
    EXECUTION_AFFECTING_CLASSES, DEFAULT_FAILURE_WINDOW_SEC,
    DEFAULT_ATTEMPT_WINDOW_SEC, DEFAULT_OPEN_SEC,
)

def decide(cfg: GuardConfig, ts: int | None) -> dict:
    now = _now(ts)
    state = _load_state(cfg.state_file)
    new_state, decision = evaluate_decision(state, cfg, now)
    _save_state(cfg.state_file, new_state)
    return decision

def record(cfg: GuardConfig, result: str, ts: int | None) -> dict:
    now = _now(ts)
    state = _load_state(cfg.state_file)
    new_state, result_dict = apply_outcome(state, cfg, result, now)
    _save_state(cfg.state_file, new_state)
    return result_dict

# ... same pattern for _status, reset, set_safe_mode
```

What remains in `recovery_guard.py`: `_load_state`, `_save_state`, `_now`, the 5 wrapper functions, `parse_args`, `_cfg_from_args`, `_parse_bool_token`, `_resolve_execution_affecting`, `main`. ~170 LOC.

### Step 3: Write tests

File: `tests/test_recovery_guard_core.py`

15 tests as specified above. Each test:
1. Creates state via `default_state()`
2. Creates config via `make_cfg(...)` helper
3. Calls core functions with explicit timestamps
4. Asserts on the returned decision/state

No filesystem, no mocking, no subprocess, no cleanup.

Run: `python3 -m pytest tests/test_recovery_guard_core.py -v`

### Step 4: Verify callers unchanged

The CLI interface is identical. Verify:

```bash
# These should produce identical output before/after:
python3 scripts/recovery_guard.py status \
  --action-class gateway-restart \
  --state-file /tmp/test-guard.json

python3 scripts/recovery_guard.py decide \
  --action-class gateway-restart \
  --state-file /tmp/test-guard.json

python3 scripts/recovery_guard.py record \
  --action-class gateway-restart \
  --state-file /tmp/test-guard.json \
  --result success
```

Callers (`watchdog.sh`, `recovery_override.py`, `rollback_trigger.py`) all call via subprocess — they don't import from `recovery_guard.py`. No changes needed.

## What This Does NOT Change

- CLI interface (arguments, output format, exit codes) — identical
- State file format (JSON structure) — identical
- Subprocess call patterns from watchdog/override/rollback — unchanged
- `recovery_detectors.py` — already clean, no changes
- `recovery_audit_sink.py` — I/O orchestration, no extraction needed
- `recovery_override.py` — operator CLI, no extraction needed
- `rollback_trigger.py` — orchestration CLI, no extraction needed

## What This Enables

1. **15 tests covering every state transition** — currently zero
2. **Property-based testing** — feed random sequences of decide/record calls, assert invariants hold (state is always valid, CLOSED→OPEN only via threshold, HALF_OPEN allows exactly one probe)
3. **Reuse** — dashboard could import `compute_status()` directly instead of shelling out
4. **Reasoning** — you can read `recovery_guard_core.py` and understand the entire state machine without tracing file paths

## Risk

Minimal. The wrapper functions in `recovery_guard.py` are trivial (load → call core → save). The core functions are copy-pasted from the existing code with I/O removed. If a bug is introduced, the existing integration path (watchdog → guard → action) catches it immediately — the watchdog runs every 2 minutes.

## Estimated Effort

| Step | Effort |
|------|--------|
| Create `recovery_guard_core.py` with extracted functions | 30 min |
| Update `recovery_guard.py` to use imports | 15 min |
| Write 15 tests | 30 min |
| Manual verification (CLI, watchdog dry-run) | 15 min |
| **Total** | **~90 min** |
