# Script / Cron / Service Registry (T515)

Last audited: 2026-02-25 17:10 UTC
Auditor: analyst

Audit sources used:
- `crontab -l`
- `systemctl --user list-units --type=service --all`
- `systemctl --user list-unit-files --type=service --type=timer`
- `systemctl --user list-timers --all`
- `/etc/systemd/system/openclaw-task-executor.service`
- `/etc/systemd/system/openclaw-dashboard.service`
- `~/.openclaw/cron/jobs.json`
- `scripts/` + `.archive/scripts/` existence checks
- direct script call graph scan from active scripts

## Executive summary

- User crontab entries: **4**
  - Healthy paths: 2
  - Broken/missing script paths: 2
- systemd user services/timers (colony-relevant): **20** units tracked below
  - Running services: 7
  - Enabled but currently inactive/dead: 7 services + 2 timers
  - Timers actively waiting: 3
- systemd system-level services found: **2** (`openclaw-task-executor`, `openclaw-dashboard`) enabled but currently inactive
- OpenClaw cron jobs in `~/.openclaw/cron/jobs.json`: **4**
  - Enabled: 1
  - Disabled: 3
- Scheduler-referenced workspace paths: **19**
  - Missing now: **8** (`scripts/auth_gate.py`, `scripts/dashboard_watchdog.py`, `scripts/gateway_degradation_watchdog.py`, `scripts/housekeeping_instance.sh`, `scripts/hourly-diagnostic.sh`, `scripts/telegram-sla-monitor.sh`, `scripts/wa_personal.mjs`, `scripts/whatsapp_digest.py`)

Incident logged during audit:
- `inc_20260225_170944_fa0hw` (warning/config-error): missing script paths in active cron/systemd config.

---

## A) User crontab registry

### 1) `scripts/hourly-diagnostic.sh` (**MISSING**)
- **How it runs:** user crontab
- **Schedule/trigger:** `0 */2 * * *` (every 2 hours)
- **Purpose:** hourly diagnostics (name indicates health/diagnostic sweep)
- **Dependencies:** unknown currently (script file missing from `scripts/`)
- **Owner/creator:** unknown (not present in tracked path)
- **Notes:** stale crontab entry; currently points to non-existent file

### 2) `scripts/telegram-sla-monitor.sh` (**MISSING**)
- **How it runs:** user crontab
- **Schedule/trigger:** `*/2 * * * *` (every 2 minutes)
- **Purpose:** Telegram SLA monitoring (name-based)
- **Dependencies:** unknown currently (script file missing from `scripts/`)
- **Owner/creator:** unknown (not present in tracked path)
- **Notes:** stale crontab entry; currently points to non-existent file

### 3) `scripts/incident_ingest.py`
- **How it runs:** user crontab + called by another script (`scripts/watchdog.sh`)
- **Schedule/trigger:** crontab `*/2 * * * *` + watchdog tail-call
- **Purpose:** ingest `data/incidents/*.jsonl` into SQLite (`incidents.db`) with bookmark offsets
- **Dependencies:** reads `data/incidents/*.jsonl`; writes `data/incidents/incidents.db`, `data/incidents/.ingest_bookmarks.json`
- **Owner/creator:** `krandder` (created 2026-02-24; git add commit)

### 4) `scripts/session_delivery_guard.py`
- **How it runs:** user crontab
- **Schedule/trigger:** `*/5 * * * *`
- **Purpose:** validates Telegram group session delivery targets; clears broken routing fields for safety
- **Dependencies:** reads/writes `~/.openclaw/agents/*/sessions/sessions.json`; emits incidents via `scripts/incident.py`
- **Owner/creator:** unknown (local/untracked in current git history)

---

## B) systemd user services/timers registry

### 5) `openclaw-gateway.service`
- **How it runs:** systemd user service (enabled, running)
- **Schedule/trigger:** starts on user session/default target; restarts on failure
- **Purpose:** OpenClaw Gateway process (`openclaw ... gateway --port 18789`)
- **Dependencies:** `~/.config/openclaw/secrets.env`, network, token env, local Node runtime
- **Owner/creator:** systemd unit in `~/.config/systemd/user/openclaw-gateway.service` (local file; not in repo)

### 6) `openclaw-chromium.service`
- **How it runs:** systemd user service (enabled, running)
- **Schedule/trigger:** starts with default target, keeps headless Chromium alive
- **Purpose:** CDP browser target for OpenClaw browser tooling
- **Dependencies:** Chromium binary, profile dir `~/.openclaw/chromium-profile`
- **Owner/creator:** local user unit file (not repo-tracked)

### 7) `task-dashboard.service`
- **How it runs:** systemd user service (enabled, running)
- **Schedule/trigger:** on start/boot of user target
- **Purpose:** Task dashboard API/UI (`scripts/task_dashboard_server.py`)
- **Dependencies:** `~/.config/openclaw/task-dashboard.env`, task state/data files, helper scripts
- **Owner/creator:** unit local; script owner `krandder` (created 2026-02-18)
- **Notes:** dashboard script references missing helpers in `scripts/` (`taskmaster_sync.py`, `snapshot_link_resolver.py`, `5why_export_incidents.py`) that currently only exist under `.archive/scripts/`

### 8) `townhall-mvp.service`
- **How it runs:** systemd user service (enabled, running)
- **Schedule/trigger:** default target
- **Purpose:** TownHall MVP dashboard (`scripts/townhall_mvp_server.py`)
- **Dependencies:** Python runtime, workspace data
- **Owner/creator:** script created by `krandder` (2026-02-23)

### 9) `snapshot-link-signer-dashboard.service`
- **How it runs:** systemd user service (enabled, running)
- **Schedule/trigger:** default target
- **Purpose:** signer dashboard on `:3002` (`apps/snapshot-link-signer-dashboard/server.js`)
- **Dependencies:** `data/snapshot_link_ops.json`, `data/snapshot_link_ops_history.jsonl`
- **Owner/creator:** local unit file (not repo-tracked)

### 10) `auth-gate.service` (**running, exec path missing on disk**)
- **How it runs:** systemd user service (enabled, running)
- **Schedule/trigger:** default target; restart always
- **Purpose:** auth gate on `:3100`
- **Dependencies:** configured to run `scripts/auth_gate.py` (file currently missing)
- **Owner/creator:** local unit file (not repo-tracked)
- **Notes:** currently running process still alive, but restart would likely fail unless script restored

### 11) `claude-proxy.service`
- **How it runs:** systemd user service (enabled, running)
- **Schedule/trigger:** default target
- **Purpose:** Claude proxy (`claude-max-api-proxy` standalone server)
- **Dependencies:** Node global module `/usr/lib/node_modules/claude-max-api-proxy`
- **Owner/creator:** local unit file

### 12) `claude-telegram-bot.service`
- **How it runs:** systemd user service (enabled, currently inactive/dead)
- **Schedule/trigger:** manual/start on demand
- **Purpose:** Telegram fallback Claude bot (`scripts/telegram_claude_bot.py`)
- **Dependencies:** `%h/.config/openclaw/claude-telegram.env`
- **Owner/creator:** script is local/untracked

### 13) `codex-telegram-bot.service`
- **How it runs:** systemd user service (enabled, currently inactive/dead)
- **Schedule/trigger:** manual/start on demand
- **Purpose:** Telegram fallback Codex bot (`scripts/telegram_codex_bot.py`)
- **Dependencies:** `%h/.config/openclaw/codex-telegram.env`
- **Owner/creator:** script is local/untracked

### 14) `whatsapp-personal-listener.service` (**inactive; exec path missing on disk**)
- **How it runs:** systemd user service (enabled, currently inactive/dead)
- **Schedule/trigger:** manual/start on demand
- **Purpose:** WhatsApp personal inbox listener (`scripts/wa_personal.mjs listen`)
- **Dependencies:** Baileys auth dir `data/whatsapp/auth`
- **Owner/creator:** configured script path missing in `scripts/`; copy exists at `.archive/scripts/wa_personal.mjs` (created by `krandder`, 2026-02-23)

### 15) `colony-self-update.timer` -> `colony-self-update.service` **(DEAD — superseded)**
- **Status:** disabled/inactive. Replaced by `workspace-merge-main.timer` (2026-03-04).
- **Old purpose:** ran `infra/host/self-update.sh` (`git reset --hard origin/main`) every 5 min.
- **Replacement:** `workspace-merge-main.timer` merges `origin/main` into workspace branch without destroying local state.

### 16) `colony-watchdog.timer` -> `colony-watchdog.service`
- **How it runs:** systemd timer (enabled, active/waiting)
- **Schedule/trigger:** `OnBootSec=1min`, `OnUnitActiveSec=2min`
- **Purpose:** colony watchdog health/autofix (`scripts/watchdog.sh`)
- **Dependencies:** gateway health URL, task state file, incident/logging helpers; calls `scripts/incident_ingest.py`
- **Owner/creator:** `watchdog.sh` created by `krandder` (2026-02-24)

### 17) `dashboard-watchdog.timer` -> `dashboard-watchdog.service` (**timer elapsed/inactive**) 
- **How it runs:** systemd timer (enabled, currently elapsed)
- **Schedule/trigger:** `OnBootSec=90`, `OnUnitActiveSec=60`
- **Purpose:** dashboard auto-remediation using `scripts/dashboard_watchdog.py`
- **Dependencies:** configured script path missing in `scripts/`; archive copy exists `.archive/scripts/dashboard_watchdog.py`
- **Owner/creator:** archive script created by `krandder` (2026-02-23)

### 18) `gateway-degradation-watchdog.timer` -> `gateway-degradation-watchdog.service` (**inactive/dead**) 
- **How it runs:** systemd timer (enabled, currently inactive/dead)
- **Schedule/trigger:** `OnBootSec=2min`, `OnUnitActiveSec=2min`
- **Purpose:** detect sustained gateway error signatures + controlled restart
- **Dependencies:** configured script path missing in `scripts/`; archive copy exists `.archive/scripts/gateway_degradation_watchdog.py`
- **Owner/creator:** archive script created by `krandder` (2026-02-23)

### 19) `housekeeping-instance.timer` -> `housekeeping-instance.service` (**inactive/dead**)
- **How it runs:** systemd timer (enabled, currently inactive/dead)
- **Schedule/trigger:** `OnCalendar=*-*-* 03:40:00 UTC`
- **Purpose:** workspace housekeeping cleanup
- **Dependencies:** configured script path missing in `scripts/`; archive copy exists `.archive/scripts/housekeeping_instance.sh`
- **Owner/creator:** archive script created by `krandder` (2026-02-23)

---

## C) systemd system-level registry

### 20) `/etc/systemd/system/openclaw-task-executor.service`
- **How it runs:** systemd (system scope; enabled, currently inactive/dead)
- **Schedule/trigger:** boot target (`multi-user.target`) or manual start
- **Purpose:** run task executor daemon (`scripts/task-executor.mjs`)
- **Dependencies:** `.taskmaster/tasks/tasks.json`, OpenClaw CLI, helper scripts (notably `scripts/task-prompt-builder.mjs`)
- **Owner/creator:** system unit local to host (not repo-tracked)

### 21) `/etc/systemd/system/openclaw-dashboard.service`
- **How it runs:** systemd (system scope; enabled, currently inactive/dead)
- **Schedule/trigger:** boot target/manual start
- **Purpose:** alternate system-scope dashboard launch (`scripts/task_dashboard_server.py`)
- **Dependencies:** same script as user service; can conflict operationally if both scopes used
- **Owner/creator:** system unit local to host

---

## D) OpenClaw cron job registry (`~/.openclaw/cron/jobs.json`)

### 22) `b3c8f201-willian-checkin-weekly` (enabled)
- **How it runs:** OpenClaw internal cron scheduler (`sessionTarget=isolated`, `agentTurn`)
- **Schedule/trigger:** `0 10 * * 1,4` America/Sao_Paulo (Mon/Thu)
- **Purpose:** weekly Telegram check-in message to Willian
- **Dependencies:** OpenClaw scheduler + message tool; target Telegram ID `951966123`
- **Owner/creator:** unknown from file alone (not git-tracked metadata)

### 23) `544fc9bb-a480-46d1-a405-f4bbfd026406` (disabled)
- **How it runs:** OpenClaw cron (isolated agent turn)
- **Schedule/trigger:** daily 09:00 America/Sao_Paulo (disabled)
- **Purpose:** GTD daily check-in DM to Kas
- **Dependencies:** message send to Telegram `1129753305`
- **Owner/creator:** unknown

### 24) `e44dba86-6544-497e-9d39-45dd678e71da` (disabled, stale script path)
- **How it runs:** OpenClaw cron (isolated agent turn)
- **Schedule/trigger:** daily 09:00 UTC (disabled)
- **Purpose:** WhatsApp followups digest
- **Dependencies:** references missing `scripts/whatsapp_digest.py`
- **Owner/creator:** unknown

### 25) `67d17231-fc53-4ac7-a845-2250b07b64c4` (disabled)
- **How it runs:** OpenClaw cron (`sessionTarget=main`, `systemEvent`)
- **Schedule/trigger:** day 30 monthly at 09:00 UTC (disabled)
- **Purpose:** financial reminder/task creation flow
- **Dependencies:** main session processing + Taskmaster update routines
- **Owner/creator:** unknown

---

## E) Called-by-another-script registry (transitive runtime)

These are not directly scheduled by cron/systemd but are invoked by active scheduled scripts/services.

### 26) `scripts/task-prompt-builder.mjs`
- **How it runs:** called by `scripts/task-executor.mjs`
- **Schedule/trigger:** every task dispatch cycle under executor
- **Purpose:** build per-task agent prompts
- **Dependencies:** task metadata, AGENTS conventions, task state
- **Owner/creator:** `krandder` (created 2026-02-23)

### 27) `scripts/incident.py` and `scripts/incident.sh`
- **How it runs:** called by guards/watchdogs (`session_delivery_guard.py`, `watchdog.sh`, others)
- **Schedule/trigger:** event-driven on anomalies
- **Purpose:** structured incident emission
- **Dependencies:** writes `data/incidents/*.jsonl`; may notify Telegram depending on severity
- **Owner/creator:** `incident.sh` created by `krandder` (2026-02-24); `incident.py` tracked in repo (active)

### 28) `scripts/task_state_export.py` + `scripts/task_log_append.py`
- **How it runs:** called by `scripts/task_dashboard_server.py`
- **Schedule/trigger:** dashboard refresh/API routes and task log writes
- **Purpose:** task-state materialization + structured task-log append
- **Dependencies:** `.taskmaster/tasks/tasks.json`, `team/TASK_LOG.md`, dashboard data outputs
- **Owner/creator:** `krandder` (created 2026-02-23)

---

## F) scripts/ active vs dead-code candidates

Method used:
- Collected direct `ExecStart`/cron/job references.
- Marked scripts as “directly active” only if referenced by active scheduler config.
- Marked “transitively active” if called by a directly active script.

### Directly active (present and referenced)
- `scripts/watchdog.sh`
- `scripts/incident_ingest.py`
- `scripts/session_delivery_guard.py`
- `scripts/task-executor.mjs`
- `scripts/task_dashboard_server.py`
- `scripts/telegram_claude_bot.py` (service currently inactive)
- `scripts/telegram_codex_bot.py` (service currently inactive)
- `scripts/townhall_mvp_server.py`

### Referenced but missing (high-priority cleanup)
- `scripts/auth_gate.py`
- `scripts/dashboard_watchdog.py`
- `scripts/gateway_degradation_watchdog.py`
- `scripts/housekeeping_instance.sh`
- `scripts/hourly-diagnostic.sh`
- `scripts/telegram-sla-monitor.sh`
- `scripts/wa_personal.mjs`
- `scripts/whatsapp_digest.py`

### Transitive active helper scripts
- `scripts/task-prompt-builder.mjs`
- `scripts/incident.py`
- `scripts/incident.sh`
- `scripts/task_state_export.py`
- `scripts/task_log_append.py`

### Candidate dead code / not currently wired to schedulers (sample)
- `scripts/browser_relay_aws_mac_audit.py`
- `scripts/browser_relay_token_repair.py`
- `scripts/delegate.py`
- `scripts/library.py`
- `scripts/taskmaster_spawn_wrapper.py`
- `scripts/task_daily_summary.py` (newly added in T518; not yet scheduler-wired)
- `scripts/townhall_bond_migrate.py`
- `scripts/townhall_bond_schema.py`
- `scripts/townhall_proposal_schema.py`

These should be treated as **candidates** (not confirmed dead) until call-sites outside cron/systemd are ruled out.

---

## Recommended follow-ups (separate tasks)

1) **Fix scheduler drift after `.archive/` migration**
- either restore missing scripts under `scripts/`, or update unit/crontab paths to `.archive/scripts/...` (if archive is intended runtime home)
- remove stale crontab entries for missing scripts

2) **Decide canonical service scope**
- keep either user-scope or system-scope for dashboard/executor; avoid dual definitions drifting

3) **Create machine-readable companion file**
- generate `data/script-registry.json` from this doc + command outputs for future diff-based audits

4) **Wire or remove dormant jobs**
- disabled cron jobs referencing missing scripts should be fixed or deleted
