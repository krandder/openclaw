# Dashboard Runtime Runbook (Canonical)

Purpose: single source of truth for how the Task Dashboard is served, reloaded, and verified on this host.

## Runtime ownership

- Bind URL (remote/Tailscale access): `http://100.71.71.17:3000`
- Equivalent local access on host: `http://127.0.0.1:3000`
- Process: `/usr/bin/python3 /home/ubuntu/.openclaw/workspace/scripts/task_dashboard_server.py`
- Service manager: `systemd --user`
- Unit: `task-dashboard.service`

### URL usage rule (project convention)

- **Worker running on host** should default to `127.0.0.1` for local probes/checks.
- **Human remote access** should use fixed host IP `100.71.71.17`.
- Functional checks are equivalent; do not treat this as a product bug unless content differs between endpoints.

## Verify current runtime

```bash
ss -ltnp | rg ':3000\b'
ps -ef | rg 'task_dashboard_server.py' | rg -v rg
systemctl --user status task-dashboard.service --no-pager
```

Expected:
- listener on `100.71.71.17:3000`
- python process for `task_dashboard_server.py`
- `task-dashboard.service` active/running

## Reload / restart after UI code changes

```bash
systemctl --user restart task-dashboard.service
systemctl --user is-active task-dashboard.service
```

## Deterministic live verification

1. Probe page:
```bash
curl -sS 'http://100.71.71.17:3000/tasks/480' | head -c 4000
```
2. Check for expected marker in served HTML (example):
```bash
curl -sS 'http://100.71.71.17:3000/tasks/480' | rg 'Back to dashboard|/\?tab=tasks|/tasks/'
```

## If restart appears to not apply changes

1. Confirm file edited at expected path:
```bash
rg -n 'EXPECTED_MARKER' /home/ubuntu/.openclaw/workspace/scripts/task_dashboard_server.py
```
2. Confirm serving unit/process actually maps to this file:
```bash
ps -fp "$(systemctl --user show -p MainPID --value task-dashboard.service)"
```
3. If mismatch, identify actual server process on port 3000 and restart owning runtime.

## Task contract requirement (for future dashboard tasks)

Every dashboard task must include these acceptance fields:
- Runtime target: `task-dashboard.service`
- Reload command: `systemctl --user restart task-dashboard.service`
- Verification URL(s): concrete page(s), e.g. `/tasks/<id>`
- Verification marker(s): exact text/selector expected in served HTML
- Fallback diagnostics: `ss/ps/systemctl` triage commands

Without these fields, dashboard tasks are under-specified and should be revised before execution.
