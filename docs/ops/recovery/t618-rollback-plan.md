# T618 Rollback Plan — Guarded Auto-Recovery Runner

Date: 2026-02-26 UTC
Task: T741 (docs refresh over T618 controls)

## Purpose
Document how to operate and roll back guarded auto-recovery safely, with auditable evidence.

This plan covers:
- guard and audit integration points
- guard failure triggers and safe-mode behavior
- state/audit inspection commands
- rollback patch + trigger sequence to revert to safe mode with low blast radius

---

## 1) Integration points (what is wired)

Guarded recovery path in `scripts/watchdog.sh`:
- Guard engine: `scripts/recovery_guard.py`
- Guard state file: `data/recovery/watchdog-recovery-state.json`
- Guard decision/action log: `data/recovery/watchdog-actions.jsonl`
- Audit sink: `scripts/recovery_audit_sink.py`
- Audit task id default: `RECOVERY_AUDIT_TASK_ID=636`

Action classes currently guarded from watchdog flows:
- `gateway-restart`
- `executor-restart`
- `exporter-restart`

Guard gate points:
1. `decide` before an action attempt (allow/block with reason)
2. `record` after result (`success` or `failure`)
3. audit sink entries for attempt/block/success/failure phases

Execution-affecting safe-mode classes from guard engine:
- `gateway-restart`
- `executor-restart`
- `cron-force-run`
- `provider-fallback-switch`

If safe mode is active, these action classes are blocked with `reason=safe_mode_active`.

---

## 2) Guard failure/block triggers (operator interpretation)

Treat these as guard-state signals requiring operator attention:

- `guard_missing`
  - `recovery_guard.py` is missing or inaccessible.
- `guard_error`
  - guard invocation failed (parse/runtime error).
- `breaker_open`
  - action class is OPEN; open window not elapsed.
- `cooldown_active`
  - cooldown interval still active.
- `half_open_probe_consumed`
  - HALF_OPEN already consumed probe.
- `retry_budget_exhausted`
  - attempts exceeded allowed retry budget.
- `safe_mode_active`
  - execution-affecting action intentionally blocked in safe mode.

Escalate to rollback/safe mode if any of these hold:
1. `guard_error` or `guard_missing` repeats >1 cycle.
2. Same action class loops in `breaker_open` while detector remains failing.
3. Repeated `retry_budget_exhausted` on critical classes.
4. Audit sink cannot persist entries (loss of action traceability).

---

## 3) Guard-state and audit inspection commands (copy/paste)

From repo root (`/home/ubuntu/.openclaw/workspace`):

```bash
# 1) Inspect current guard state file
jq . data/recovery/watchdog-recovery-state.json

# 2) Inspect one action class quickly (example: gateway-restart)
jq '.actions["gateway-restart"]' data/recovery/watchdog-recovery-state.json

# 3) Check safe mode bit
jq '.safeMode' data/recovery/watchdog-recovery-state.json

# 4) Tail structured guard decision/action log
tail -n 50 data/recovery/watchdog-actions.jsonl

# 5) Extract blocked decisions with reasons
jq -c 'select(.phase=="decide" and .payload.allow==false) | {ts,actionClass,reason:.payload.reason,state:.payload.stateAfter}' data/recovery/watchdog-actions.jsonl | tail -n 30

# 6) Query guard status directly for an action class
python3 scripts/recovery_guard.py status \
  --action-class gateway-restart \
  --state-file data/recovery/watchdog-recovery-state.json \
  --cooldown-sec 120 \
  --retry-budget 6 \
  --open-sec 1200 \
  --failure-threshold 3 \
  --failure-window-sec 900 \
  --attempt-threshold 6 \
  --attempt-window-sec 1800 \
  --min-success-rate 0.40 \
  --execution-affecting auto

# 7) Correlate runtime symptoms
openclaw status | sed -n '1,120p'
systemctl --user status watchdog.service watchdog.timer --no-pager -n 40
journalctl --user -u watchdog.service -n 120 --no-pager
```

---

## 4) Rollback patch/trigger plan (safe-mode first)

## Phase A — Immediate blast-radius reduction (recommended first)

1) Freeze execution-affecting auto-recovery via safe mode:

```bash
python3 scripts/recovery_guard.py set-safe-mode \
  --state-file data/recovery/watchdog-recovery-state.json \
  --active true \
  --reason "t618-rollback-activation"
```

2) Verify safe mode latched:

```bash
jq '.safeMode' data/recovery/watchdog-recovery-state.json
```

3) Keep watchdog running for visibility, but confirm actions are blocked by guard (`safe_mode_active`).

Decision threshold to proceed to Phase B:
- continue to Phase B if unsafe churn continues or guard/audit integrity is impaired.

## Phase B — Runtime rollback to manual-safe operations

Stop automated recovery loops and switch to manual operations:

```bash
systemctl --user stop watchdog.timer watchdog.service 2>/dev/null || true
systemctl --user disable watchdog.timer 2>/dev/null || true
```

Validate no new watchdog actions append:

```bash
before=$(wc -l < data/recovery/watchdog-actions.jsonl 2>/dev/null || echo 0)
sleep 20
after=$(wc -l < data/recovery/watchdog-actions.jsonl 2>/dev/null || echo 0)
echo "before=$before after=$after"
```

Pass condition: line count unchanged while services are stopped.

## Phase C — Code-level rollback patch (if defect is in T618 path)

Revert guarded runner implementation files to known-good revision:

```bash
git checkout -- scripts/watchdog.sh scripts/recovery_guard.py scripts/tests/test_recovery_guard.py
```

Optional: if audit sink coupling is implicated:

```bash
git checkout -- scripts/recovery_audit_sink.py
```

Then restart in controlled dry-run first:

```bash
bash scripts/watchdog.sh --dry-run --verbose
```

Only re-enable service after dry-run output is clean and audited.

---

## 5) Trigger matrix for rollback decision

Execute **Phase A immediately** when:
- repeated `guard_error`/`guard_missing`
- repeated false-positive recoveries causing churn
- uncertain state transitions and operator cannot verify safety quickly

Execute **Phase B** when:
- guard blocks are not sufficient to stop instability
- watchdog loop continues to produce harmful side effects
- on-call requires manual-only control

Execute **Phase C** when:
- root cause is confirmed in T618 guard/watchdog logic
- patch-level revert is lower risk than hot-fixing in-place

---

## 6) Recovery to normal operations (exit from rollback)

Prerequisites:
- root cause documented
- dry-run passes
- audit sink writes confirmed
- guard state sane (`CLOSED` or expected `HALF_OPEN` progression)

Re-enable in this order:
1. keep safe mode active, start watchdog service/timer
2. monitor logs/actions for one canary window
3. disable safe mode only after stable window completes

Disable safe mode:

```bash
python3 scripts/recovery_guard.py set-safe-mode \
  --state-file data/recovery/watchdog-recovery-state.json \
  --active false \
  --reason "t618-rollback-clear"
```

---

## 7) Audit trail expectations (must-have)

For every rollback activation, record:
- trigger reason + timestamp
- commands executed (exact shell lines)
- operator/agent identity
- resulting state snapshot refs:
  - `data/recovery/watchdog-recovery-state.json`
  - tail excerpt from `data/recovery/watchdog-actions.jsonl`
- go/no-go decision for re-enable

Never delete state/audit files during incident handling; archive snapshots if rotation is required.
