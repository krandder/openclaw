# Cron inventory

Generated: 2026-02-14 (UTC)

Updated: 2026-03-04 (UTC)

## System crontab (OS-level)

Source of truth: `infra/host/crontab` — installed by `setup.sh` via `crontab <file>`.
Do NOT edit with `crontab -e` on the host. A daily drift detector alerts if they diverge.

| Schedule | Script | Purpose |
|----------|--------|---------|
| `0 */2 * * *` | `scripts/hourly-diagnostic.sh` | Diagnostics snapshot |
| `*/2 * * * *` | `scripts/telegram-sla-monitor.sh` | Telegram SLA monitor |
| `*/2 * * * *` | `scripts/incident_ingest.py` | Incident ingest |
| `*/5 * * * *` | `scripts/session_delivery_guard.py` | Session delivery guard |
| `*/5 * * * *` | `scripts/usage_ingest.py` | Usage ingest |
| `*/5 * * * *` | `infra/host/claw-idle-killer.sh` | Kill idle claude-claw tmux sessions (>30min) |
| `0 6 * * *` | `infra/host/crontab-drift-check.sh` | Crontab drift detector |

## OpenClaw internal crons (app-level)

These are managed by the OpenClaw gateway runtime in `cron/jobs.json`, not the system crontab.

## Canonical routine progress reporter
- **ef5d92b1 — Tasks progress ping** (enabled)
  - sessionTarget=isolated, delivery=none, sends via message tool (silent) inside payload.
  - Current health snapshot (from `cron list`): lastDurationMs=18218 (~18s), consecutiveErrors=0 (lastStatus=ok).
  - Risk: still above <10s target; remaining overhead likely agentTurn/tool routing. Continue deterministic refactor path (T148) and consider switching this cron to an exec-only/systemEvent runner if agentTurn overhead persists.

## Latest health snapshot (2026-02-15T00:04Z)
From `cron list`:
- ef5d92b1 lastDurationMs=19658, lastStatus=ok, consecutiveErrors=0
- f882cf04 lastDurationMs=11126, lastStatus=ok, consecutiveErrors=0
- 3eeb71c9 lastDurationMs=11429, lastStatus=ok, consecutiveErrors=0

Change applied:
- Patched **3eeb71c9 Dashboard change notifier** cadence from **60s → 300s** to avoid overlapping main-session systemEvent workloads while we validate runtime behavior.

Local timing evidence (deterministic scripts, no Telegram send):
- `python3 scripts/taskmaster_sync.py` real≈0.08s
- `python3 scripts/progress_ping_delta.py --dry-run` real≈0.08s

Implication:
- The heavy runtime is no longer explained by the scripts themselves; the remaining latency is likely in the cron payload execution environment (agentTurn/systemEvent overhead and/or waiting on tool routing). We should see ef5d92b1 lastDurationMs drop on the next post-refactor runs.

## Safety monitor
- **f882cf04 — Host safety guardrail monitor (Kas)** (enabled)
  - delivery=none (no direct send), designed to output only on WARN/CRITICAL.
  - Latest runtime dropped to ~11.1s after switching to deterministic `scripts/host_safety_probe.py`; remaining overhead likely agentTurn/tool routing.

## Internal-only notifier
- **3eeb71c9 — Dashboard change notifier (internal)** (enabled)
  - sessionTarget=main systemEvent; should not message Kas.

## Other enabled scheduled comms
- **544fc9bb — Daily GTD check-in** (enabled)
- **e44dba86 — WhatsApp followups digest** (enabled)

## Disabled / legacy / should remain off
Potentially noisy/overlapping reporters (keep disabled):
- 4214bdeb — “Progress update” (disabled, would announce to Telegram)
- 6c273c8a — “Tasks digest” (disabled; superseded by ef5d92b1)
- c56852f2 — “Kas progress update every 10min” (disabled)
- 8ae76920 — “Browser debug updates” (disabled)

Non-core comms (disabled):
- 5d814c8f, e4519931 — accountability pings to Adriana (disabled)

## Recommendation
- Do not remove historical disabled jobs yet; treat as audit artifacts.
- Focus stabilization work on ef5d92b1 (timeouts) and refactor to deterministic script (T148).

## Model override pinning (2026-02-15)
To prevent a bad *default* model config (or missing-provider fallback) from stalling critical cron jobs,
we pin explicit model overrides on key `agentTurn` crons:
- Task worker `a79546d4` -> `openai-codex/gpt-5.3-codex`
- Tasks progress ping `ef5d92b1` -> `openai-codex/gpt-5.3-codex`
- Host safety monitor `f882cf04` -> `openai-codex/gpt-5.3-codex`

This reduces the blast radius of config edits and makes stalls self-heal faster.
