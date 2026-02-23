# Dashboard Governance Checklist (T388)

## Objective
Define explicit governance controls for the task dashboard so operational decisions are based on trusted, fresh, and owned data.

## 1) Source-of-truth controls
- **Canonical data files:**
  - Task state: `.taskmaster/tasks/tasks.json`
  - Execution history: `TASK_LOG.md`
  - Durable incidents: `5WHY.md`
  - Durable decisions: `DECISIONS.md`
- **Dashboard role:** read-model + controlled write surface (status/note actions must map back to canonical stores via locked append/update helpers).
- **No shadow state:** dashboard caches must be derivable from canonical files; document every cache file and regeneration command.

## 2) Freshness SLOs
- **Task list freshness:** ≤ 30s lag from canonical `tasks.json` update.
- **Activity feed freshness:** ≤ 60s lag from `TASK_LOG.md` append.
- **Incidents panel freshness:** ≤ 120s lag from `5WHY.md` updates.
- **Cron/health cards freshness:** ≤ 120s lag from latest run artifact.

### Freshness breach policy
- If lag exceeds SLO for 2 consecutive checks, mark panel state as **STALE**.
- If stale > 10 minutes, escalate to owner-on-call and log incident candidate in `5WHY.md`.

## 3) Ownership model
- **Primary owner:** Hermes Task Worker (integrity of task lifecycle and task log evidence).
- **Secondary owner:** Dashboard service maintainer (rendering, cache/index correctness, auth/access).
- **Escalation owner:** Ops lane (service health, restart/runbook execution, access-path failures).

## 4) Escalation paths
1. **Data mismatch** (dashboard vs canonical files)
   - Action: run parity check + reindex.
   - If mismatch persists after one retry: open 5WHY incident candidate, mark affected panels STALE.
2. **Freshness breach**
   - Action: verify watcher/timer process + file mtime progression.
   - If unresolved in 10 min: page escalation owner; apply degraded read-only mode if needed.
3. **Write-path failure** (status/note not persisted)
   - Action: block further write UI actions, show error banner, require operator recovery.
   - Record TASK_LOG evidence line with failed action and dependency.

## 5) Verification checklist (runbook quick pass)
- [ ] Dashboard task count matches `.taskmaster/tasks/tasks.json`.
- [ ] Latest TASK_LOG line is visible in dashboard activity feed within 60s.
- [ ] A controlled status transition persists to `tasks.json` and reflects back in UI.
- [ ] No panel older than its freshness SLO.
- [ ] Error banners present for stale/mismatch conditions.

## 6) Evidence requirements
For each governance verification run, capture:
- UTC timestamp
- Commit/hash or runtime version
- Files checked
- Result per checklist item (pass/fail)
- Remediation taken (if any)

## 7) Minimal recurring cadence
- **Per deploy:** full checklist
- **Daily:** freshness + parity spot-check
- **After incident:** full checklist + one follow-up within 24h
