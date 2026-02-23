# T386 — CEO Ops Scorecard Inventory + Ownership Map

Date: 2026-02-18 (UTC)

## Objective
Build a CEO-level weekly scorecard baseline for Futarchy Labs ops system using current Hermes/OpenClaw operating surfaces.

## KPI Inventory (v1)
1. **Task Throughput**
   - Metric: tasks done/week, by priority (high/medium/low)
   - Source: `.taskmaster/tasks/tasks.json`
   - Owner: Task Worker (main session)

2. **Blocked Work Pressure**
   - Metric: blocked_count, blocker recurrence signatures, blocker age
   - Source: `tasks.json` + `TASK_LOG.md` + `5WHY.md`
   - Owner: Task Worker + incident loop

3. **Execution Reliability**
   - Metric: cron success/failure ratio, timeout count, stale-run count
   - Source: cron runs + `TASK_LOG.md` watchdog/guard lines
   - Owner: Ops lane (worker + cron guardrails)

4. **Dashboard Freshness**
   - Metric: exporter heartbeat age, degraded mode occurrences, p95 `/api/state.json`
   - Source: `data/task-dashboard/exporter-heartbeat.json`, dashboard `_meta`
   - Owner: Dashboard service + watchdog

5. **Incident Hygiene**
   - Metric: incidents opened/closed, mean time to control, repeated signatures
   - Source: `5WHY.md`
   - Owner: Main worker (single writer)

6. **Dependency Escalation Effectiveness**
   - Metric: external dependency asks issued vs resolved, median resolution time
   - Source: `TASK_LOG.md` blocker lines
   - Owner: CEO ops protocol lane

## Weekly Review Output (minimum)
- 3 wins (completed high-impact tasks)
- 3 active risks (with owners and dates)
- Top blockers needing external dependency
- Next 7-day priority sequence

## Gaps Found
- No single rendered scorecard page aggregating all KPIs into one panel yet.
- Dependency-resolution SLA tracking is implicit in logs; needs structured extraction.
- Some watchdog events are noisy and should be collapsed into summary rollups.

## Next Steps
- T387: formalize weekly cadence template and decision rhythm.
- T388: define governance checks and ownership handoff rules.
- T389: standardize one-clear-ask dependency protocol with SLA fields.
