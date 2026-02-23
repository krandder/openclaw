# Task state contract (v1)

This defines the canonical JSON document consumed by the local dashboard (T21+) to display:
- Taskmaster task status (source of truth)
- Local runtime service health (systemd --user)
- WhatsApp pipeline freshness/counters (optional)

## Generator

`scripts/task_state_contract.py`

Usage:

- Pretty:
  - `scripts/task_state_contract.py --pretty`
- Compact:
  - `scripts/task_state_contract.py`

## Schema

Top-level keys:

- `schema`: currently `openclaw.task_state.v1`
- `generated_at`: UTC ISO timestamp
- `workspace`: workspace absolute path
- `tasks`:
  - `source`: path to Taskmaster JSON (`.taskmaster/tasks/tasks.json`)
  - `counts`: status counts (pending/in-progress/blocked/done/other)
  - `items`: raw Taskmaster tasks array (id/title/status/etc)
- `recent_logs`:
  - `task_log`: path to `TASK_LOG.md`
  - `task_log_mtime`: UTC ISO mtime
- `services.systemd_user`: list of `systemctl --user show` snapshots for key services
- `whatsapp`: best-effort operational signal
  - inbox/db paths + mtimes
  - ingest_state json (checkpoint)
  - db_counts for core tables

## Safety / privacy

- This contract intentionally **does not emit any secrets**.
- Only safe metadata is included (paths, mtimes, table counts, systemd state).

## Next

- T21 will serve this JSON via a local-only web UI.
- T22 will define access/auth model (SSH tunnel vs other).
