# Recovery Runtime State (T618/T741)

This directory stores runtime guard state + action audit artifacts for watchdog auto-recovery.

## Files

- `watchdog-recovery-state.json`
  - Persistent breaker/safe-mode state used by `scripts/recovery_guard.py`.
  - Includes:
    - `safeMode.active|reason|updatedAt`
    - per-action-class state under `actions.*` (`state`, `openUntil`, `cooldownUntil`, attempts/successes/failures, etc.)

- `watchdog-actions.jsonl`
  - Append-only JSONL action log emitted by `scripts/watchdog.sh` guard hooks.
  - Contains decision and record events (`phase=decide|record`) with payloads.

## Integration points

Runtime writers/readers:
- `scripts/watchdog.sh`
  - calls `recovery_guard.py decide/record`
  - appends to `watchdog-actions.jsonl`
- `scripts/recovery_guard.py`
  - reads/writes `watchdog-recovery-state.json`
  - supports `status`, `decide`, `record`, `reset`, `set-safe-mode`
- `scripts/recovery_audit_sink.py`
  - separate required audit sink for recovery events (T636)

## Quick inspection commands

Run from `/home/ubuntu/.openclaw/workspace`:

```bash
# Full guard state
jq . data/recovery/watchdog-recovery-state.json

# Safe mode status
jq '.safeMode' data/recovery/watchdog-recovery-state.json

# One action class state
jq '.actions["gateway-restart"]' data/recovery/watchdog-recovery-state.json

# Tail guard action history
tail -n 40 data/recovery/watchdog-actions.jsonl

# Blocked decisions summary
jq -c 'select(.phase=="decide" and .payload.allow==false) | {ts,actionClass,reason:.payload.reason,state:.payload.stateAfter}' data/recovery/watchdog-actions.jsonl | tail -n 30
```

## Safe-mode control (guarded auto-recovery kill switch)

Enable safe mode (blocks execution-affecting action classes):

```bash
python3 scripts/recovery_guard.py set-safe-mode \
  --state-file data/recovery/watchdog-recovery-state.json \
  --active true \
  --reason "manual-rollback"
```

Disable safe mode after stabilization:

```bash
python3 scripts/recovery_guard.py set-safe-mode \
  --state-file data/recovery/watchdog-recovery-state.json \
  --active false \
  --reason "resume-automation"
```

## Guard-failure triggers to escalate

Escalate to rollback plan (`docs/ops/recovery/t618-rollback-plan.md`) when observed repeatedly:
- `guard_missing` / `guard_error`
- `breaker_open` loops while detector remains failing
- `retry_budget_exhausted` on critical action classes
- audit sink or action-log write failures

## Data handling policy

- Treat both files as incident evidence.
- Do **not** delete during active incidents.
- If manual edits are unavoidable, archive a timestamped snapshot first.
