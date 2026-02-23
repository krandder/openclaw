# HEARTBEAT.md

## Mission
Keep proactive awareness in the main session, with low noise and high signal.

## Canonical task sources
- `TASKS.md` = source of truth for open tasks/priorities.
- `TASK_LOG.md` = execution history, blockers, retries, and outcomes.
- `DECISIONS.md` = durable decision log (choices that must persist across sessions/crons).

## Heartbeat rules
1. Continue open tasks from `TASKS.md` (highest priority first).
2. If blocked, retry once using one reasonable alternative/fallback.
3. If still blocked after fallback, escalate with a concise blocker report.
4. Send an update only when there is **new progress**, a **state change**, a **blocker**, or **completion**.
5. If no meaningful delta, reply exactly: `HEARTBEAT_OK`.
6. Move heavy, long-running, or precise-timing work to isolated cron jobs.

## Dashboard edits (Kas)
- A cron job watches `data/task-dashboard/events.jsonl` and injects internal system events when Kas changes status/adds notes via the dashboard.
- These are **internal-only** signals to help Hermes react; do not notify Kas unless action is required.

## Update format (when there is a delta)
- What changed
- Why it matters
- Next step / what I need from Kas (if anything)

## Quiet behavior
- Avoid no-op pings.
- Prefer concise updates over frequent updates.
