# Gateway Deactivating Stall — Incident Response Runbook

## Scope
Use this runbook when `openclaw-gateway.service` enters a prolonged `deactivating` state, misses heartbeats, or stops processing cron/session work.

## Preconditions
- Access: shell on host as `ubuntu` (or operator with `systemctl --user` access).
- Do **not** run parallel restart attempts from multiple terminals.
- Keep one incident operator; others observe only.

## 1) Fast diagnosis (2–3 min)

```bash
# Service state + recent transitions
systemctl --user status openclaw-gateway.service --no-pager -l

# Last 200 log lines with warnings/errors
journalctl --user -u openclaw-gateway.service -n 200 --no-pager

# Is gateway API responsive?
openclaw gateway status

# Check scheduler visibility
openclaw cron status
openclaw cron list --json | jq '.jobs | length'
```

### Classify
- **A. Healthy but noisy**: service active + scheduler active + no hard errors → no restart; capture evidence and continue monitoring.
- **B. Soft stall**: service active/deactivating but API slow/unresponsive, backlog grows.
- **C. Hard failure**: service failed/inactive/crashing loop.

## 2) Recovery sequence (single-writer)

### Step 1 — Graceful restart
```bash
openclaw gateway restart
sleep 5
systemctl --user status openclaw-gateway.service --no-pager -l
openclaw gateway status
```

If still stalled after ~60s, continue.

### Step 2 — Controlled systemd restart
```bash
systemctl --user restart openclaw-gateway.service
sleep 5
systemctl --user status openclaw-gateway.service --no-pager -l
journalctl --user -u openclaw-gateway.service -n 120 --no-pager
```

If still deactivating/unresponsive, continue.

### Step 3 — Last-resort kill + clean start
```bash
# Identify and terminate hung gateway process (only if restart did not recover)
pkill -f "openclaw.*gateway" || true
sleep 2
systemctl --user start openclaw-gateway.service
sleep 5
systemctl --user status openclaw-gateway.service --no-pager -l
openclaw gateway status
```

## 3) Post-recovery verification checklist

Run all checks before declaring resolved:

```bash
# Core health
openclaw gateway status
openclaw cron status
openclaw cron list --json | jq '.jobs[] | {id,name,enabled}'

# Ensure no burst of failing runs after restart
openclaw cron runs --job ef5d92b1-bd03-4a16-96b5-e4f410e0ff75 --limit 5 --json
openclaw cron runs --job f882cf04-7f5d-46f3-a8d4-8e037f631938 --limit 5 --json

# Dashboard/API quick check (local)
curl -fsS http://127.0.0.1:3000/health || true
```

### Functional smoke checks
- Telegram intake/outbound path shows no backlog/error spike.
- Dashboard loads and task data endpoint responds.
- No repeated `timeout`/CLI flag errors in new gateway journal lines.

## 4) Rollback / escalation

If recovery fails after Step 3:
1. Freeze non-critical cron jobs (disable only heavy/nonessential jobs).
2. Keep only safety-critical monitoring jobs enabled.
3. Capture evidence bundle:
   - `systemctl --user status openclaw-gateway.service -l`
   - `journalctl --user -u openclaw-gateway.service -n 400 --no-pager`
   - `openclaw cron list --json`
   - `openclaw cron runs --limit 50 --json`
4. Record blocker + dependency in `TASK_LOG` and corresponding `5WHY` incident.

## 5) Exit criteria (incident resolved)
- Gateway remains `active (running)` for at least 10 minutes after restart.
- Two consecutive scheduled cycles of key jobs complete without timeout.
- No repeated stall signature in journal during the observation window.

## Notes
- Prefer deterministic script-based crons over multi-step LLM/tool chains for reliability-sensitive jobs.
- Avoid repeated manual restarts in quick succession; each attempt should include verification evidence.
