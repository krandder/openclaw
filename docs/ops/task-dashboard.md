# Task Dashboard

A small web UI for viewing (and optionally editing):
- Taskmaster task state (from `.taskmaster/tasks/tasks.json`)
- Local service health (systemd --user)
- Cron status and recent runs

By default on this instance, it binds to the instance Tailscale IP (see `DASH_BIND`) and is reachable over Tailscale.

## Run (foreground)

```bash
cd /home/ubuntu/.openclaw/workspace

# View-only:
DASH_BIND=127.0.0.1 DASH_PORT=3000 python3 scripts/task_dashboard_server.py

# With write endpoints enabled (token required for POST):
DASH_BIND=127.0.0.1 DASH_PORT=3000 DASH_TOKEN=... python3 scripts/task_dashboard_server.py
```

Open:
- http://127.0.0.1:3000/
- http://127.0.0.1:3000/api/state.json
- http://127.0.0.1:3000/api/export.json?mode=tasks

`/api/export(.json)` is a stable integration payload:
- `mode=full` (default): wraps the entire dashboard state in `{ generatedAt, mode, summary, state }`
- `mode=tasks`: returns `{ generatedAt, mode, summary, tasks }` for lightweight consumers

## Run via systemd --user

1) Install unit:

```bash
mkdir -p ~/.config/systemd/user
cp /home/ubuntu/.openclaw/workspace/systemd/task-dashboard.service ~/.config/systemd/user/task-dashboard.service
```

2) Create the env file (required):

```bash
mkdir -p ~/.config/openclaw
cp /home/ubuntu/.openclaw/workspace/.env.task-dashboard.example ~/.config/openclaw/task-dashboard.env
chmod 600 ~/.config/openclaw/task-dashboard.env
# edit and set DASH_TOKEN=...
```

3) Enable:

```bash
systemctl --user daemon-reload
systemctl --user enable --now task-dashboard.service
```

Check:

```bash
systemctl --user status task-dashboard.service --no-pager
```

Stop:

```bash
systemctl --user disable --now task-dashboard.service
```

## Auth

- `GET /api/state.json` is read-only.
- All `POST /api/...` endpoints require `DASH_TOKEN` to be set and the request header:
  - `X-Auth-Token: <token>`

Example:

```bash
curl -H "X-Auth-Token: $DASH_TOKEN" -H "Content-Type: application/json"   -d {note:hello}   http://127.0.0.1:3000/api/task/1/note
```

## Token rotation

1) Update `~/.config/openclaw/task-dashboard.env` (set a new `DASH_TOKEN`).
2) Restart:

```bash
systemctl --user restart task-dashboard.service
```

3) Confirm wrong-token requests return 401.
