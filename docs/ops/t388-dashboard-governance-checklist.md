# Dashboard Governance Checklist

**Task:** T388
**Owner:** CEO Ops
**Last updated:** 2026-02-23

---

## Purpose

Define what the dashboard shows, where the data comes from, how fresh it must be, who owns each data source, and what happens when something goes stale or breaks.

---

## 1. Data Source Registry

Every piece of data shown on the dashboard has a single source of truth, an owner, and a freshness SLO.

| # | Data surface | Source of truth | Dashboard file | Owner | Freshness SLO | How it's refreshed |
|---|-------------|-----------------|----------------|-------|---------------|-------------------|
| D1 | **Task list + status** | `.taskmaster/tasks/tasks.json` | `data/task-dashboard/state.json` | Task Worker | < 15 min | `scripts/task_state_export.py --write` (called by exporter cron or on task state change) |
| D2 | **Task log entries** | `team/TASK_LOG.md` | Embedded in `state.json` `.taskLog` | Task Worker | < 15 min | Same exporter cycle as D1 |
| D3 | **SLO metrics** | Dashboard self-probe | `data/task-dashboard/slo.json` | Dashboard service | < 15 min | `scripts/dashboard_slo_probe.py` (called by exporter pre-export) |
| D4 | **SLO event history** | Probe results | `data/task-dashboard/slo_events.jsonl` | Dashboard service | Append-only | Written by SLO probe on each run |
| D5 | **Cron job health** | `/home/ubuntu/.openclaw/cron/jobs.json` | `data/cron-health.json` | Cron system | < 30 min | Derived by exporter from `openclaw cron list` |
| D6 | **Host health** | System probes | `data/host-health/probes.json` | Host safety probe | < 30 min | `scripts/host_safety_probe.py` |
| D7 | **Incident tracker** | `team/5WHY.md` | Parsed during export | Hermes (main session) | Event-driven | Updated on incident creation/state change |
| D8 | **Exporter heartbeat** | Exporter self-report | `data/task-dashboard/exporter-heartbeat.json` | Exporter script | < 15 min | Written at end of each `task_state_export.py` run |
| D9 | **Watchdog state** | Dashboard watchdog | `data/task-dashboard/watchdog_state.json` | Dashboard service | < 5 min | Written by watchdog on each probe cycle |
| D10 | **Lane runtime** | Lane system | `data/lane-runtime/leases.json` + `run_task_map.jsonl` | Task Worker | < 15 min | Updated by lane scripts during task execution |
| D11 | **Agent map** | Task-to-session mapping | `data/task-dashboard/agent_map.json` | Task Worker | Event-driven | Updated when tasks are dispatched/completed |
| D12 | **Task metadata** | Manual annotations | `data/task-dashboard/task_meta.json` | Hermes / Analyst | Event-driven | Updated by dashboard write API or scripts |

---

## 2. Freshness SLOs

### Tiers

| Tier | Target | Meaning | Data surfaces |
|------|--------|---------|--------------|
| **Real-time** | < 5 min | Must reflect current system state | D9 (watchdog) |
| **Operational** | < 15 min | Acceptable lag for task/ops views | D1, D2, D3, D8, D10 |
| **Background** | < 30 min | Supporting context, not time-critical | D5, D6 |
| **Event-driven** | On change | No periodic refresh; updated when source changes | D4, D7, D11, D12 |

### Freshness check formula

For any data source with a `generatedAt` or `ts` timestamp:

```
staleness = now_utc - source_timestamp
healthy = staleness < SLO_threshold
```

### Current freshness probe

The SLO probe (`scripts/dashboard_slo_probe.py`) already checks three endpoints:
- `/` (dashboard HTML)
- `/app.js` (frontend JS)
- `/api/state.json` (data API)

**SLO targets (from `slo.json`):**
- Uptime: >= 99.0%
- Error rate: <= 1.0%
- p95 latency: <= 1200ms

---

## 3. Ownership Matrix

Each data surface has a **writer** (who produces the data) and a **governor** (who's responsible when it breaks).

| Data surface | Writer (produces data) | Governor (accountable) | Escalation path |
|-------------|----------------------|----------------------|-----------------|
| D1 Task list | `task_state_export.py` | Hermes | Governor restarts exporter; if persists > 30 min, file 5WHY |
| D2 Task log | `task_log_append.py` | Hermes | Check TASK_LOG.md write permissions and disk space |
| D3 SLO metrics | `dashboard_slo_probe.py` | Hermes | Verify dashboard service is up; restart if needed |
| D5 Cron health | `task_state_export.py` (derives from cron) | Hermes | Check `openclaw cron list`; re-enable disabled jobs |
| D6 Host health | `host_safety_probe.py` | Hermes | Check disk/CPU/memory; clear safe mode if false positive |
| D7 Incidents | Manual (hermes/human) | CEO | Review 5WHY.md for stale open incidents |
| D9 Watchdog | Dashboard service internal | Hermes | Restart `task-dashboard.service` |
| D10 Lane runtime | Lane scripts | Hermes | Check `leases.json` for expired active leases |

---

## 4. Degradation Modes

The dashboard operates in three modes:

| Mode | Condition | Behavior | User-visible signal |
|------|-----------|----------|-------------------|
| **HEALTHY** | All data sources within SLO | Normal operation | Green indicators |
| **DEGRADED** | `state.json` age > 15 min OR any SLO target breached | Dashboard shows stale warning; `degraded: true` in state.json | Yellow/amber banner |
| **OFFLINE** | Dashboard service down OR `state.json` unreadable | No dashboard available | Service returns 5xx or timeout |

### Degraded mode triggers (from `state.json`):
```json
{
  "degraded": true,
  "fallbackReason": "exporter_stale | state_unreadable | slo_breach"
}
```

### Recovery from degraded:
1. Check `exporter-heartbeat.json` — is the exporter running?
2. Check `systemctl status task-dashboard` — is the service up?
3. Run `python3 scripts/task_state_export.py --write` manually
4. If state.json updates and dashboard responds, mode returns to HEALTHY

---

## 5. Escalation Paths

### Automated escalation

| Condition | Detection | Automated action | Manual escalation if unresolved |
|-----------|-----------|-----------------|-------------------------------|
| Exporter stale > 15 min | Watchdog checks `exporter-heartbeat.json` age | Watchdog restarts dashboard service | Governor (hermes) investigates; file 5WHY if > 30 min |
| Dashboard 5xx | SLO probe `slo_events.jsonl` shows errors | Watchdog restarts service (tracked in `watchdog_state.json`) | Governor checks systemd logs; file 5WHY if > 3 restarts/day |
| Host safe mode | `host_safety_probe.py` sets `safeMode: true` | Worker pauses; safe mode banner displayed | Clear disk/CPU pressure; reset safe mode |
| Cron job errors | `consecutiveErrors > 0` in `cron-health.json` | None (detection only) | Governor reviews job config and logs |
| state.json corruption | Exporter can't parse | Falls back to `state.lastgood.json` | Governor re-runs exporter; if persists, check tasks.json |

### Manual escalation ladder

```
Level 0: Self-healing (watchdog restarts, fallback to lastgood)
   |
   v  If unresolved after 15 min
Level 1: Governor (hermes) — restart services, re-run exporters, check configs
   |
   v  If unresolved after 30 min
Level 2: CEO — review incident, decide priority, assign 5WHY
   |
   v  If unresolved after 2 hours
Level 3: Human operator — SSH access, systemd investigation, manual recovery
```

---

## 6. Governance Checklist (run weekly during WOR)

### Source-of-truth validation
- [ ] `state.json` `generatedAt` is < 15 min old at time of check
- [ ] `state.json` task count matches `.taskmaster/tasks/tasks.json` task count
- [ ] `state.lastgood.json` exists and is < 24h old (fallback is available)
- [ ] `degraded` field is `false`

### Freshness SLO compliance
- [ ] `slo.json` 24h uptime >= 99.0%
- [ ] `slo.json` 24h error rate <= 1.0%
- [ ] `slo.json` 24h p95 latency <= 1200ms
- [ ] `exporter-heartbeat.json` `ts` is < 15 min old
- [ ] `cron-health.json` `generatedAt` is < 30 min old

### Ownership + services
- [ ] `task-dashboard.service` is `active` (check `data/host-health/probes.json` `.services`)
- [ ] `openclaw-gateway.service` is `active`
- [ ] Watchdog has not restarted dashboard > 3 times in past 7 days (check `watchdog_state.json` history)
- [ ] No cron job has `consecutiveErrors > 0` in `cron-health.json`

### Incident hygiene
- [ ] No open 5WHY incidents related to dashboard or exporter older than 14 days
- [ ] Any recurring dashboard failure signatures have a prevention control in place

### Data integrity
- [ ] `state.json` `counts` fields sum correctly (done + blocked + pending + in-progress + review + stuck + backlog = total tasks)
- [ ] No task in `state.json` has a status not in `ALLOWED_STATUS_LIST` (pending, in-progress, blocked, stuck, backlog, review, done)
- [ ] `agent_map.json` has entries for all currently in-progress tasks

---

## 7. Verification Commands

Run these to validate governance checks programmatically:

```bash
# Source-of-truth freshness
python3 -c "
import json
from datetime import datetime, timezone
s = json.load(open('data/task-dashboard/state.json'))
gen = datetime.fromisoformat(s['generatedAt'])
age = (datetime.now(timezone.utc) - gen).total_seconds()
print(f'state.json age: {age:.0f}s ({\"OK\" if age < 900 else \"STALE\"})')
print(f'degraded: {s.get(\"degraded\", \"unknown\")}')
print(f'counts: {json.dumps(s[\"counts\"])}')
"

# SLO compliance
python3 -c "
import json
s = json.load(open('data/task-dashboard/slo.json'))
d = s['overall']['24h']
print(f'24h uptime: {d[\"uptimePct\"]}% ({\"OK\" if d[\"uptimePct\"] >= 99.0 else \"BREACH\"})')
print(f'24h errors: {d[\"errorRatePct\"]}% ({\"OK\" if d[\"errorRatePct\"] <= 1.0 else \"BREACH\"})')
print(f'24h p95:    {d[\"p95LatencyMs\"]}ms ({\"OK\" if d[\"p95LatencyMs\"] <= 1200 else \"BREACH\"})')
"

# Service health
python3 -c "
import json
h = json.load(open('data/host-health/probes.json'))
for svc, status in h.get('services', {}).items():
    flag = 'OK' if status == 'active' else 'DOWN'
    print(f'{svc}: {status} ({flag})')
"

# Exporter heartbeat
python3 -c "
import json
from datetime import datetime, timezone
hb = json.load(open('data/task-dashboard/exporter-heartbeat.json'))
ts = datetime.fromisoformat(hb['ts'].replace('Z','+00:00'))
age = (datetime.now(timezone.utc) - ts).total_seconds()
print(f'exporter heartbeat age: {age:.0f}s ({\"OK\" if age < 900 else \"STALE\"})')
print(f'last ok: {hb[\"ok\"]}, duration: {hb[\"durationMs\"]}ms')
"

# Cron health
python3 -c "
import json
c = json.load(open('data/cron-health.json'))
print(f'enabled jobs: {c[\"summary\"][\"enabled\"]} / {c[\"summary\"][\"jobs\"]}')
print(f'erroring: {c[\"summary\"][\"erroring\"]}')
for j in c['jobs']:
    if j['consecutiveErrors'] > 0:
        print(f'  ALERT: {j[\"name\"]} has {j[\"consecutiveErrors\"]} consecutive errors')
"

# Watchdog restart frequency
python3 -c "
import json, time
w = json.load(open('data/task-dashboard/watchdog_state.json'))
week_ago = (time.time() - 7*86400) * 1000
recent = [e for e in w.get('history',[]) if e.get('ts',0) > week_ago]
failed = [e for e in recent if e.get('failed')]
print(f'watchdog events (7d): {len(recent)}, failures: {len(failed)}')
if w.get('lastRestartAtMs'):
    age_h = (time.time()*1000 - w['lastRestartAtMs']) / 3600000
    print(f'last restart: {age_h:.1f}h ago')
"
```

---

## 8. Known Gaps (as of 2026-02-23)

1. **Cron health telemetry incomplete** — `taskWorker`, `idleWatchdog`, and `tasksProgressPing` fields in `cron-health.json` are null. The task worker cron is disabled. This means D5 is partially blind.

2. **7-day SLO is CRIT** — `slo.json` shows 7-day uptime at 88.9% (below 99% target), driven by gateway/dashboard outages earlier in the week. 24h is healthy at 99.95%.

3. **Exporter heartbeat is stale** — `exporter-heartbeat.json` last ran 2026-02-21, which is > 48h ago. The exporter may not be running on a schedule.

4. **No automated freshness alert** — When `state.json` goes stale, the watchdog detects it but there's no push notification to the CEO (only the dashboard banner changes).

5. **state.json has no schema version** — If the export format changes, the frontend could break silently. Should add a `schemaVersion` field.

### Recommended follow-up tasks
- Restore task worker cron and verify cron-health telemetry populates
- Add push notification (Telegram) when dashboard enters DEGRADED mode for > 15 min
- Add `schemaVersion` to `state.json` export
- Create automated WOR governance check script that runs all Section 7 commands and outputs pass/fail summary
