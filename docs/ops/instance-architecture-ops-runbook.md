# Instance Architecture + Ops Runbook (Sanitized)

This is the single-source runbook for the Hermes AWS instance stack.

## 0) Instance specs

- **Type:** t3.xlarge (4 vCPU, 16 GB RAM)
- **Disk:** 200 GB gp3 EBS
- **Swap:** 12 GB (`/swapfile`)
- **Region:** sa-east-1
- **OS:** Ubuntu 22.04

## 1) Core components (what runs here)

- **OpenClaw Gateway** (`openclaw-gateway.service`)
  - Entrypoint: `node .../openclaw/dist/index.js gateway --port 18789`
  - Role: main orchestration/API runtime for sessions, tools, cron.
  - Bind: `127.0.0.1:18789` (+ local companion listener `127.0.0.1:18792`).

- **Headless Chromium (CDP)** (`openclaw-chromium.service`)
  - Entrypoint: `chromium-browser --remote-debugging-port=18801 ...`
  - Role: browser automation target for OpenClaw browser profile.
  - Bind: `127.0.0.1:18801` only.

- **Task Dashboard** (`task-dashboard.service`)
  - Entrypoint: `python3 scripts/task_dashboard_server.py`
  - Role: local ops/task dashboard API + UI.
  - Bind: `100.71.71.17:3000` (Tailscale interface).

- **WhatsApp personal listener** (`whatsapp-personal-listener.service`)
  - Entrypoint: `node scripts/wa_personal.mjs listen`
  - Role: personal WhatsApp listener/bridge.
  - Current observed state: installed/enabled unit; may be inactive unless started.

- **Telegram fallback bots**
  - `codex-telegram-bot.service` → `python scripts/telegram_codex_bot.py`
  - `claude-telegram-bot.service` → `python scripts/telegram_claude_bot.py`
  - Role: fallback Telegram responders.

## 2) Network/ports (sanitized)

Observed listeners:
- `127.0.0.1:18789` / `127.0.0.1:18792` → OpenClaw gateway local endpoints
- `127.0.0.1:18801` → Chromium CDP
- `100.71.71.17:3000` → Task Dashboard over Tailscale
- `0.0.0.0:3001` → auxiliary local service (non-critical to core runbook)

Operator intent:
- Keep control-plane services loopback-bound where possible (`127.0.0.1`).
- Expose dashboard via Tailscale interface only.

## 3) Systemd user units + timers

### Always-on user services
- `openclaw-gateway.service`
- `openclaw-chromium.service`
- `task-dashboard.service`
- `codex-telegram-bot.service`
- `claude-telegram-bot.service`
- `whatsapp-personal-listener.service` (enabled; may be intentionally stopped)

### OpenClaw ops timers (enabled unless noted)
- `openclaw-5why-backup.timer`
- `openclaw-host-health-probes.timer`
- `openclaw-host-metrics-anomaly.timer`
- `openclaw-host-safety-probe.timer`
- `openclaw-idle-watchdog.timer`
- `openclaw-llm-usage-snapshot.timer`
- `openclaw-models-guard.timer`
- `openclaw-safety-probe.timer`
- `openclaw-sessions-housekeep.timer`
- `openclaw-task-notify.timer`
- `openclaw-worker-kick.timer`
- `openclaw-ops-heartbeat.timer` (installed, currently disabled)
- `openclaw-progress-ping.timer` (installed, currently disabled)

## 3b) System crontab

Source of truth: `infra/host/crontab` — installed by `setup.sh`.
Do NOT edit with `crontab -e`. A daily drift detector (`crontab-drift-check.sh`) alerts on mismatch.

See `docs/ops/cron-inventory.md` for full list.

## 3c) Claude Code sessions (claude-claw)

Claude Code sessions run in tmux on the host (`claw-N`). Managed via:
- `infra/host/claude-claw.sh` — SSH wrapper with slot management, reconnect loop
- `infra/host/claude-local.sh` — local equivalent (no SSH/tmux)
- `infra/host/lib-claude-slots.sh` — shared slot library
- `infra/host/claw-idle-killer.sh` — kills idle sessions (>30min, cron)

Slot maps stored locally at `~/.config/claude-claw/slots-{host}.tsv`.

## 4) Data/layout directories (operator map)

- Workspace repo: `/home/ubuntu/.openclaw/workspace`
- OpenClaw runtime root: `/home/ubuntu/.openclaw`
- Gateway config: `~/.openclaw/openclaw.json`
- Cron store: `~/.openclaw/cron/jobs.json`
- Cron run logs: `~/.openclaw/cron/runs/*.jsonl`
- Sessions state: `~/.openclaw/data/sessions/sessions.json`
- Chromium profile: `~/.openclaw/chromium-profile`
- Dashboard state/artifacts: `workspace/data/task-dashboard/*`

## 5) Standard restart procedures

### Full-stack restart (safe order)
```bash
systemctl --user daemon-reload
systemctl --user restart openclaw-chromium.service
systemctl --user restart openclaw-gateway.service
systemctl --user restart task-dashboard.service
systemctl --user restart codex-telegram-bot.service
systemctl --user restart claude-telegram-bot.service
# optional if needed:
systemctl --user restart whatsapp-personal-listener.service
```

### OpenClaw-only restart (CLI)
```bash
openclaw gateway restart
```

## 6) Verification checklist (operator handoff)

Run all checks after restart:

```bash
# unit health
systemctl --user --no-pager --full status \
  openclaw-chromium.service openclaw-gateway.service task-dashboard.service \
  codex-telegram-bot.service claude-telegram-bot.service

# listeners
ss -ltnp | egrep '18789|18792|18801|3000'

# gateway high-level status
openclaw status

# task dashboard endpoint
curl -fsS http://100.71.71.17:3000/api/health

# quick cron health snapshot
python3 /home/ubuntu/.openclaw/workspace/scripts/task_state_export.py >/dev/null
jq '.cronTelemetry.summary // .summary' /home/ubuntu/.openclaw/workspace/data/task-dashboard/state.json
```

Success criteria:
- Gateway + Chromium + Dashboard + fallback bots are active/running.
- Expected ports are listening on intended interfaces.
- `openclaw status` returns healthy runtime.
- Dashboard health endpoint responds.

## 7) SSH access recovery (e.g. banner timeout / SSH port stall)

When SSH fails with `Connection timed out during banner exchange`, use this sequence first.

```bash
# If SSH still works from any access path:
systemctl --user status colony-watchdog.service --no-pager
tail -n 120 /home/ubuntu/.openclaw/workspace/logs/watchdog.log | sed -n '1,200p'
```

If SSH remains unreachable, use EC2 console / SSM access:

```bash
sudo systemctl status ssh sshd --no-pager --full
sudo ss -ltnp | grep -E ':(22|ssh)'
sudo ps -ef | grep -E ' [s]sh[d]?'
sudo journalctl -u ssh -n 200 --no-pager --output=short-iso
sudo journalctl -u sshd -n 200 --no-pager --output=short-iso
```

Collect a triage artifact before/after any manual action:

```bash
bash /home/ubuntu/.openclaw/workspace/scripts/ssh_incident_snapshot.sh ssh-banner-timeout
```

Artifacts are written to:

`~/.openclaw/workspace/data/ssh-incidents/*.log`

Then restart SSH and re-check:

```bash
sudo systemctl restart ssh || sudo systemctl restart sshd
```

For repeated, stuck SSH incidents from AWS-side access, use this deterministic helper:

```bash
bash /home/ubuntu/.openclaw/workspace/scripts/aws_ssh_recover.sh \
  --ip 56.125.38.221 \
  --action stop-start \
  --region sa-east-1 \
  --verify-ssh-host 56.125.38.221
```

The helper writes a deterministic artifact to:

`~/.openclaw/workspace/data/ssh-incidents/aws-ssh-recover-<timestamp>.log`

After recovery, rerun section 6 and confirm dashboard + gateway checks are clean.

## 8) Troubleshooting quick map

- Gateway down:
  - `journalctl --user -u openclaw-gateway.service -n 200 --no-pager`
- Browser automation failing:
  - `journalctl --user -u openclaw-chromium.service -n 200 --no-pager`
  - confirm `127.0.0.1:18801` listening
- Dashboard unreachable:
  - `journalctl --user -u task-dashboard.service -n 200 --no-pager`
  - verify bind on Tailscale IP:3000
- Cron anomalies:
  - inspect `~/.openclaw/cron/jobs.json`
  - inspect latest `~/.openclaw/cron/runs/<job-id>.jsonl`

## 8) Notes

- This document intentionally excludes secrets/tokens and private webhook URLs.
- Keep it updated whenever units, ports, or storage paths change.
