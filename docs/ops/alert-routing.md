# Alert Routing (T536)

Updated: 2026-02-26

## Goal

Reduce Kas DM noise by routing routine watchdog/task-executor alerts to the **Status Updates (Bots)** Telegram group, while reserving Kas DM for a narrow urgent set.

- Status Updates group: `-5270769777`
- Kas DM: `1129753305`

## Routing policy

### 1) Status Updates group (default for ops/task alerts)

These now route to the group only:

- Task-executor lifecycle alerts (start/review, status outcomes, blocked/retry-exhausted)
- Task-executor human-review reminders/notifications
- Watchdog SLO warnings
- Watchdog stuck-task warnings
- Watchdog allocation-health warnings
- Watchdog human-review-overdue warnings
- Watchdog dashboard service restart notices
- Watchdog pairing auto-approval notices

### 2) Urgent alerts (DM + group)

Only urgent restart categories are sent to Kas DM (and mirrored to group):

- Gateway down/restart events
- Executor service down/restart events

## Implementation

### `scripts/task-executor.mjs`

- Uses `notifyStatus(...)` for routine task alerts.
- `maybeHandleHumanReview(...)` now routes human-review notifications through `notifyStatus(...)` (Status Updates group) instead of per-human DM targets.
- Urgent runtime kill alert path remains via `notifyOps(...)` (ops group + DM only when marked critical).

### `scripts/watchdog.sh`

Introduced helper split:

- `notify_status_updates(msg)` → Status Updates group only
- `notify_kas_dm(msg)` → Kas DM only
- `notify_urgent_restart(msg)` → both group and Kas DM

Watchdog callsites updated to use these helpers by category.

## Quick verification

```bash
# Syntax
node --check scripts/task-executor.mjs
bash -n scripts/watchdog.sh

# Dry-run watchdog: confirm routing lines target group for routine alerts
scripts/watchdog.sh --dry-run --verbose
```

Expected in dry-run output:

- routine alerts logged as `DRY-RUN notify-group (-5270769777): ...`
- gateway/executor restart alerts (when triggered) use urgent helper behavior (group + DM)
