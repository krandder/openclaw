# T518 — Telegram restructuring implementation

Implemented after approval of mapping and policy decisions:

- Status Updates group: `-5270769777` (Meeting Hall (Bots), repurposed)
- Ops Alerts group: `-1003747485194` (Jose+Ie, display name "Bot (Gold)")
- CEO bot remains DM-only
- Critical incident alerts are duplicated to DM (`1129753305`)
- Added daily summary sender script

## Code changes

### 1) Task lifecycle notifications routed to Status Updates
- `scripts/task-executor.mjs`
  - Added explicit targets:
    - `TELEGRAM_STATUS_GROUP = -5270769777`
    - `TELEGRAM_OPS_GROUP = -1003747485194`
    - `TELEGRAM_DM_TARGET = 1129753305`
  - Task lifecycle notifications now use `notifyStatus(...)`.
  - Timeout kill notice now goes to ops via `notifyOps(...)`.

- `scripts/task_update.py`
  - Changed `TELEGRAM_TARGET` from DM (`1129753305`) to status group (`-5270769777`).

### 2) Incident fanout to Ops Alerts (+ DM for critical)
- `scripts/incident.py`
- `scripts/incident.mjs`

Both incident emitters now:
- Post incidents with severity `warning|error|critical` to Ops Alerts group (`-1003747485194`).
- Post **critical** incidents to DM (`1129753305`) in addition to ops group.
- Preserve non-blocking behavior (errors swallowed, no hard dependency on delivery).
- Can be disabled with `OPENCLAW_DISABLE_INCIDENT_TELEGRAM=1`.

### 3) Daily summary support
- Added `scripts/task_daily_summary.py`
  - Reads `.taskmaster/tasks/tasks.json`
  - Builds UTC daily summary (status totals + today's started/review/done/blocked)
  - Sends to status group (`-5270769777`)
  - Supports `--dry-run`

## Optional scheduler wiring (run once)

```bash
python3 scripts/task_daily_summary.py --dry-run
```

Then add a cron job via OpenClaw Cron API (example schedule 21:00 UTC daily):

```json
{
  "name": "daily-task-summary",
  "schedule": { "kind": "cron", "expr": "0 21 * * *", "tz": "UTC" },
  "payload": { "kind": "systemEvent", "text": "Run: python3 /home/ubuntu/.openclaw/workspace/scripts/task_daily_summary.py" },
  "sessionTarget": "main",
  "enabled": true
}
```

(Alternative: system cron/systemd timer if preferred in infra.)
