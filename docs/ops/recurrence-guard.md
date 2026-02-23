# Recurrence guard (auto 5-Whys trigger)

Purpose: detect **consecutive repeats of the same failure signature** across any subsystem (cron reporters, reminder relays, messaging wrappers, etc.) and automatically open a 5-Whys incident in `5WHY.md`.

This complements Taskmaster's recurring-blocker policy, but is **not limited to tasks**.

## Script
- `scripts/recurrence_guard.py`

### Trigger rule
- For a given `--component`, if the immediately previous event has the same `--signature`, the second occurrence triggers an incident.

### State
- Default state file: `data/recurrence/signatures.json`
- Override for tests/isolated runs:
  - `OPENCLAW_RECURRENCE_STATE_PATH=/path/to/state.json`
  - `OPENCLAW_5WHY_PATH=/path/to/5WHY.md`

### Example
```bash
python3 scripts/recurrence_guard.py \
  --component cron:ef5d92b1 \
  --signature progress_update_lint_failed \
  --details "progress update failed lint" \
  --context-file /tmp/cron_out.txt
```

Outputs:
- `NO_TRIGGER` on first occurrence
- `TRIGGER incident=<YYYY-MM-DD-##>` on consecutive repeat

## Integration points
- `scripts/reminder_wrapper_guard.py` now supports:
  - `--recurrence-component <id>`

When wrapper-only noise is suppressed, it records signature `wrapper_only` under that component.
