# Workspace Reorganization Plan

_Consolidates Items 5 (scripts reorganization), 6 (archive dead code), 12 (clean team/), 14 (co-locate tests), and 15 (archive dead apps)._

## Current State

### scripts/ — Flat Directory (45 files)

`scripts/` is a flat directory with 45 files across 4 languages. Every script lives at the same level regardless of its domain. Related files (e.g., `recovery_guard.py`, `recovery_detectors.py`, `recovery_override.py`, `recovery_audit_sink.py`, `rollback_trigger.py`) are not grouped.

| Domain | Files | Total LOC |
|--------|-------|-----------|
| Recovery / Resilience | 5 scripts | 1,411 |
| Incidents | 3 scripts | 421 |
| Dashboard | 1 shim + `dashboard/` package | 7 + ~5,500 |
| Townhall | 5 scripts | 1,769 |
| Task lifecycle (legacy) | 9 scripts | ~4,700 |
| Infrastructure | 3 scripts | ~820 |
| Monitoring / Watchdog | 1 script | 1,358 |
| Auth / Gateway | 2 scripts | ~240 |
| Personal tools | 2 scripts | ~740 |
| MCP / Agent bridge | 1 script | 817 |
| Standalone utilities | 2 scripts | ~1,900 |

Existing subdirectories:

| Directory | Contents | Status |
|-----------|----------|--------|
| `dashboard/` | 7 modules (config, queries, views, actions, server) | **Live** — refactored dashboard package |
| `grocery/` | Price comparison scripts | **Live** — personal tool |
| `migrations/` | DB migration scripts | **Live** — schema migrations |
| `tests/` | 13 test files | **Live** — pytest tests |

### Dead Code in scripts/ (6 files)

These are dead (executor stopped, taskcore replaced them):

| File | LOC | Reason |
|------|-----|--------|
| `task-executor.mjs` | 1,087 | Executor stopped, taskcore dispatches now |
| `task-prompt-builder.mjs` | 376 | Only used by task-executor.mjs |
| `taskmaster_spawn_wrapper.py` | 286 | Legacy taskmaster spawner, replaced by taskcore |
| `taskmaster_update_status.py` | 151 | Legacy status updater, replaced by taskcore HTTP API |
| `incident.mjs` | 159 | Being consolidated (see incident-emitter-consolidation-plan.md) |
| `task_dashboard_app.js` | N/A | Legacy JS dashboard, replaced by Python dashboard |

### tests/ — Scattered, Mostly Dead (23 files)

Test files are split across two directories with no clear logic:

| Location | Total Files | Testing Live Scripts | Testing Archived Scripts |
|----------|------------|---------------------|-------------------------|
| `tests/` (root) | 23 | 4 | 14 |
| `scripts/tests/` | 13 | 13 | 0 |
| `core/core/test/` | 6 | 6 | 0 |

**Root `tests/` breakdown:**

| Status | Files | What they test |
|--------|-------|---------------|
| **DEAD** (script archived) | 14 | `announce_delivery_classifier`, `announce_retry_normalize`, `announce_retry_policy`, `cron_delivery_normalize`, `cron_payload_lint` (×2), `cron_slo_report` (×2), `incident_lint`, `progress_update_lint`, `rate_limit`, `context_guardian_probe`, `outbound_dedup`, `progress_ping_delta`, `recurrence_guard`, `reminder_wrapper_guard`, `taskmaster_spawn_guardrails` |
| **LIVE** (dashboard) | 3 | `test_task_dashboard_terminal_marker`, `test_task_dashboard_memory_tab_layout`, `test_task_dashboard_overview_status_cards_links` |
| **LIVE** (state export) | 1 | `test_task_state_export_actor_type` |
| **LIVE** (recovery integration) | 1 | `tests/integration/recovery/test_rollback_trigger.py` |
| **UTILITY** | 1 | `run_task_dashboard_terminal_marker_check.py` (test runner script) |

### team/ — Stale Orchestrator-Era State (10 files)

`team/` was the old orchestrator's shared context directory. Its contents:

| File | Size | Status |
|------|------|--------|
| `5WHY.md` | 234K | **Stale** — incident tracker, superseded by `data/incidents/` + dashboard. Still referenced by some docs. |
| `TASKS.md` | 57K | **Dead** — task list, replaced by taskcore |
| `BOTS_README.md` | 4K | **Dead** — bot docs, replaced by `agents/` directory |
| `DECISIONS.md` | 4K | **Dead** — decision log, not referenced by anything live |
| `DELEGATION.md` | 2K | **Stale** — delegation docs, replaced by taskcore delegation |
| `ORCHESTRATOR.md` | 2K | **Dead** — old orchestrator instructions |
| `TOOLS.md` | 1K | **Stale** — referenced by `AGENTS.md` line 196 |
| `TASK_LOG.md` | <1K | **Live** — written by watchdog, gitignored. But the write path goes through `task_log_append.py` → `TASK_LOG.md` at workspace root, not `team/TASK_LOG.md` |
| `memory/` (8 files) | ~88K | **Dead** — `claw-review-memory.md`, `reliability-steward-memory.md`, `heartbeat-state.json`, etc. These were the old orchestrator's session memories. Replaced by `agents/*/MEMORY.md` |

**Live references to `team/` files:**

| File | Referenced by | Action needed |
|------|--------------|---------------|
| `team/TOOLS.md` | `AGENTS.md` line 196 | Update AGENTS.md reference |
| `team/5WHY.md` | 5 docs in `docs/ops/` | Update or note as historical |
| `team/TASK_LOG.md` | `docs/ops/t387-weekly-operating-review-template.md`, `AGENTS.md` line 241 | Update references |
| `team/memory/heartbeat-state.json` | `AGENTS.md` line 241 | Update AGENTS.md |
| `team/memory/claw-review-memory.md` | `docs/ops/t387-weekly-operating-review-template.md` | Update doc |

### apps/ — Abandoned Frontends (3 directories)

| Directory | Contents | Status |
|-----------|----------|--------|
| `apps/dashboard/` | Full Vite/React/Tailwind project (package.json, node_modules, src/) | **Dead** — live dashboard is `scripts/dashboard/` (Python) |
| `apps/snapshot-admin/` | Single `index.html` + resolver JS | **Semi-live** — referenced by `dashboard/config.py` line 23 (`SNAPSHOT_ADMIN_HTML`) |
| `apps/snapshot-link-signer-dashboard/` | `server.js` + README | **Dead** — systemd unit exists but `expected: dead` in manifest, service is inactive |

### Dead Systemd Unit Files (6 units referencing missing scripts)

These unit files in `infra/host/systemd/` reference scripts that no longer exist:

| Unit | References | Script exists? |
|------|-----------|---------------|
| `dashboard-watchdog.service` + `.timer` | `scripts/dashboard_watchdog.py` | No |
| `gateway-degradation-watchdog.service` + `.timer` | `scripts/gateway_degradation_watchdog.py` | No |
| `codex-telegram-bot.service` | `scripts/telegram_codex_bot.py` | No |
| `claude-telegram-bot.service` | `scripts/telegram_claude_bot.py` | No |
| `whatsapp-personal-listener.service` | `scripts/wa_personal.mjs` | No |
| `housekeeping-instance.service` + `.timer` | `scripts/housekeeping_instance.sh` | No |

All are marked `expected: dead` in the infrastructure manifest.

## Target State

### scripts/ — Organized into Subdirectories

```
scripts/
├── recovery/                      ← Recovery subsystem (5 files)
│   ├── __init__.py
│   ├── guard.py                   ← was recovery_guard.py
│   ├── detectors.py               ← was recovery_detectors.py
│   ├── override.py                ← was recovery_override.py
│   ├── audit_sink.py              ← was recovery_audit_sink.py
│   ├── rollback_trigger.py        ← was rollback_trigger.py
│   └── tests/                     ← co-located tests
│       ├── test_guard.py
│       ├── test_detectors.py
│       ├── test_override.py
│       ├── test_audit_sink.py
│       ├── test_rollback_trigger.py
│       ├── test_gateway_restart_audit.py
│       ├── test_watchdog_integration.py
│       └── test_rollback_integration.py  ← from tests/integration/recovery/
│
├── incidents/                     ← Incident subsystem (3 files → 2 after consolidation)
│   ├── __init__.py
│   ├── incident.py                ← was incident.py
│   ├── incident.sh                ← was incident.sh
│   └── ingest.py                  ← was incident_ingest.py
│
├── dashboard/                     ← Already exists (7 modules)
│   ├── __init__.py
│   ├── __main__.py
│   ├── server.py
│   ├── queries.py
│   ├── views.py
│   ├── actions.py
│   ├── config.py
│   └── tests/                     ← co-located tests (moved from tests/)
│       ├── test_terminal_marker.py
│       ├── test_memory_tab_layout.py
│       ├── test_overview_status_cards.py
│       └── test_state_export_actor_type.py
│
├── townhall/                      ← Townhall subsystem (6 files)
│   ├── __init__.py
│   ├── server.py                  ← was townhall_mvp_server.py
│   ├── adapter.py                 ← was townhall_adapter.py
│   ├── bond_schema.py             ← was townhall_bond_schema.py
│   ├── bond_migrate.py            ← was townhall_bond_migrate.py
│   ├── proposal_schema.py         ← was townhall_proposal_schema.py
│   ├── ci_smoke.sh                ← was townhall_ci_smoke.sh
│   └── tests/                     ← co-located tests (moved from scripts/tests/)
│       ├── test_adapter.py
│       ├── test_adapter_canonical_bonds.py
│       ├── test_bond_schema.py
│       ├── test_bond_migration.py
│       ├── test_proposal_schema.py
│       └── test_action_endpoints.py
│
├── infra/                         ← Infrastructure management (3 files)
│   ├── __init__.py
│   ├── drift_reconciler.py        ← was infra_drift_reconciler.py
│   ├── provision.py               ← was infra_provision.py
│   └── aws_ssh_recover.sh         ← was aws_ssh_recover.sh
│
├── tasks/                         ← Task lifecycle helpers (live subset)
│   ├── __init__.py
│   ├── state_export.py            ← was task_state_export.py
│   ├── state_export_writer.py     ← was task_state_export_writer.py
│   ├── log_append.py              ← was task_log_append.py
│   ├── update.py                  ← was task_update.py
│   ├── daily_summary.py           ← was task_daily_summary.py
│   ├── delegate.py                ← was delegate.py
│   └── query.py                   ← was tasks.py
│
├── monitoring/                    ← Monitoring (2 files)
│   ├── watchdog.sh                ← was watchdog.sh
│   └── session_delivery_guard.py  ← was session_delivery_guard.py
│
├── grocery/                       ← Already exists (personal)
├── migrations/                    ← Already exists
│
├── auth_gate.py                   ← Stays at root
├── openclaw-mcp-server.mjs        ← Stays at root
├── gateway-restart                ← Stays at root
├── ci_bootstrap.sh                ← Stays at root
├── usage_ingest.py                ← Stays at root
├── library.py                     ← Stays at root
├── browser_relay_aws_mac_audit.py ← Stays at root
├── browser_relay_token_repair.py  ← Stays at root
├── mcp-config.json                ← Stays at root
├── rpc_health_monitor.py          ← Stays at root
└── task_dashboard_server.py       ← 7-line shim (stays at root)
```

### tests/ — Eliminated as a Directory

After co-locating live tests and archiving dead ones, the root `tests/` directory is empty and deleted.

| Current location | Destination |
|-----------------|-------------|
| `scripts/tests/test_recovery_*.py` (5 files) | `scripts/recovery/tests/` |
| `scripts/tests/test_townhall_*.py` (6 files) | `scripts/townhall/tests/` |
| `scripts/tests/test_watchdog_recovery_integration.py` | `scripts/recovery/tests/` |
| `scripts/tests/test_gateway_restart_recovery_audit.py` | `scripts/recovery/tests/` |
| `tests/test_task_dashboard_*.py` (3 files) | `scripts/dashboard/tests/` |
| `tests/test_task_state_export_actor_type.py` | `scripts/dashboard/tests/` (it tests a function used by the dashboard) |
| `tests/integration/recovery/test_rollback_trigger.py` | `scripts/recovery/tests/` |
| `tests/run_task_dashboard_terminal_marker_check.py` | `scripts/dashboard/tests/` |
| 14 dead test files in `tests/` | `.archive/tests/` |

### team/ — Archived

Entire directory moved to `.archive/team/`. Live references updated.

| File | Action |
|------|--------|
| `team/TASK_LOG.md` | Keep at workspace root as `TASK_LOG.md` (it's already there — `task_log_append.py` writes to `ROOT / "TASK_LOG.md"`, not to `team/`) |
| `team/5WHY.md` | `.archive/team/5WHY.md` — update doc references to note historical |
| All other `team/*` | `.archive/team/` |

### apps/ — Dead Frontends Archived

| Directory | Action |
|-----------|--------|
| `apps/dashboard/` | `.archive/apps/dashboard/` — dead Vite project |
| `apps/snapshot-link-signer-dashboard/` | `.archive/apps/snapshot-link-signer-dashboard/` — service is dead |
| `apps/snapshot-admin/` | **Stays** — still referenced by live dashboard config |

After archiving, `apps/` contains only `snapshot-admin/`. Consider renaming to just keep the HTML in a more appropriate location, but that's cosmetic.

### Dead Systemd Units — Archived

```
infra/host/systemd/                     .archive/systemd/
├── dashboard-watchdog.service    →     ├── dashboard-watchdog.service
├── dashboard-watchdog.timer      →     ├── dashboard-watchdog.timer
├── gateway-degradation-watchdog.service → ...
├── gateway-degradation-watchdog.timer   → ...
├── codex-telegram-bot.service    →     ...
├── claude-telegram-bot.service   →     ...
├── whatsapp-personal-listener.service → ...
├── housekeeping-instance.service →     ...
├── housekeeping-instance.timer   →     ...
├── openclaw-chromium.service     →     ...
├── snapshot-link-signer-dashboard.service → ...
└── pnk-arb-bot.service          →     ...
```

Keep them in `.archive/systemd/` so they're recoverable but don't clutter the active unit directory.

**Note**: `claude-proxy.service` and `dashboard-api.service` stay — they're marked `enabled` in the manifest.

## Callers That Need Updating

### Recovery Scripts

| Caller | Reference | Update |
|--------|-----------|--------|
| `scripts/watchdog.sh` | `$WORKSPACE/scripts/recovery_guard.py` | → `$WORKSPACE/scripts/recovery/guard.py` |
| `scripts/watchdog.sh` | `$WORKSPACE/scripts/recovery_audit_sink.py` | → `$WORKSPACE/scripts/recovery/audit_sink.py` |
| `scripts/watchdog.sh` | source `scripts/incident.sh` | → source `scripts/incidents/incident.sh` |

### Incident Scripts

| Caller | Reference | Update |
|--------|-----------|--------|
| `infra/host/crontab-drift-check.sh` | `scripts/incident.py` | → `scripts/incidents/incident.py` |
| `infra/host/workspace-merge-main.sh` | source `scripts/incident.sh` | → source `scripts/incidents/incident.sh` |
| `scripts/infra_drift_reconciler.py` | `from incident import append_incident` | → `from incidents.incident import append_incident` |
| `scripts/session_delivery_guard.py` | subprocess `scripts/incident.py` | → `scripts/incidents/incident.py` |
| `scripts/openclaw-mcp-server.mjs` | `import { appendIncident } from "./incident.mjs"` | If consolidation hasn't run, update path |
| `infra/host/crontab` | `scripts/incident_ingest.py` | → `scripts/incidents/ingest.py` |
| `infra/host/bootstrap.sh` | same crontab path | → `scripts/incidents/ingest.py` |

### Dashboard References

| Caller | Reference | Update |
|--------|-----------|--------|
| `scripts/dashboard/config.py` | `ROOT / "scripts/task_state_export.py"` | → `ROOT / "scripts/tasks/state_export.py"` |
| `scripts/dashboard/config.py` | `ROOT / "scripts/task_log_append.py"` | → `ROOT / "scripts/tasks/log_append.py"` |

### Systemd Units

| Unit | Reference | Update |
|------|-----------|--------|
| `colony-watchdog.service` | `scripts/watchdog.sh` | → `scripts/monitoring/watchdog.sh` |
| `infra-drift-reconciler.service` | `scripts/infra_drift_reconciler.py` | → `scripts/infra/drift_reconciler.py` |
| `task-dashboard.service` | `scripts/task_dashboard_server.py` | No change (shim stays at root) |
| `auth-gate.service` | `scripts/auth_gate.py` | No change (stays at root) |

### Cron Jobs

| Cron | Reference | Update |
|------|-----------|--------|
| incident_ingest (*/2) | `scripts/incident_ingest.py` | → `scripts/incidents/ingest.py` |
| session_delivery_guard (*/5) | `scripts/session_delivery_guard.py` | → `scripts/monitoring/session_delivery_guard.py` |
| usage_ingest (*/5) | `scripts/usage_ingest.py` | No change (stays at root) |
| crontab-drift-check (daily) | `scripts/incident.py` | → `scripts/incidents/incident.py` |

### AGENTS.md References

| Line | Current | Update |
|------|---------|--------|
| ~196 | `team/TOOLS.md` | Remove reference or point to `docs/` equivalent |
| ~241 | `team/memory/heartbeat-state.json` | Remove reference (dead orchestrator state) |

### Infrastructure Manifest

`infra/infrastructure-manifest.yaml` — update script path in drift reconciler comment (line 4).

## Python Import Strategy

### `__init__.py` re-exports (recommended)

Each subdirectory gets an `__init__.py` that re-exports key functions:

```python
# scripts/incidents/__init__.py
from .incident import append_incident
```

Callers with `sys.path.insert(0, SCRIPTS_DIR)` use:
```python
from incidents import append_incident
```

### Cross-subdirectory imports after move

| File (new location) | Imports | From (new location) |
|---------------------|---------|---------------------|
| `infra/drift_reconciler.py` | `append_incident` | `incidents/incident.py` |
| `recovery/audit_sink.py` | subprocess `task_log_append.py` | `tasks/log_append.py` |
| `townhall/server.py` | `from townhall_proposal_schema import ...` | `townhall/proposal_schema.py` → `from .proposal_schema import ...` |
| `townhall/server.py` | `from townhall_bond_schema import ...` | `townhall/bond_schema.py` → `from .bond_schema import ...` |
| `townhall/server.py` | `from townhall_adapter import ...` | `townhall/adapter.py` → `from .adapter import ...` |
| `townhall/adapter.py` | `from townhall_bond_schema import ...` | → `from .bond_schema import ...` |
| `townhall/bond_migrate.py` | `from townhall_bond_schema import ...` | → `from .bond_schema import ...` |

### Test co-location imports

Tests in `scripts/recovery/tests/` import from `scripts/recovery/`:

```python
# scripts/recovery/tests/test_guard.py
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # scripts/
from recovery.guard import ...
```

Or with a conftest.py in each test directory that adds `scripts/` to sys.path.

## Implementation Steps

### Phase 1: Archive Dead Code (zero risk)

#### Step 1.1: Archive dead scripts

```bash
# Already have .archive/scripts/ with 130+ files
git mv scripts/task-executor.mjs .archive/scripts/
git mv scripts/task-prompt-builder.mjs .archive/scripts/
git mv scripts/taskmaster_spawn_wrapper.py .archive/scripts/
git mv scripts/taskmaster_update_status.py .archive/scripts/
git mv scripts/task_dashboard_app.js .archive/scripts/
# incident.mjs — archive if consolidation hasn't happened yet
git mv scripts/incident.mjs .archive/scripts/
```

#### Step 1.2: Archive dead tests

```bash
mkdir -p .archive/tests
# Tests for archived scripts (14 files)
git mv tests/test_announce_delivery_classifier.py .archive/tests/
git mv tests/test_announce_retry_normalize.py .archive/tests/
git mv tests/test_announce_retry_policy.py .archive/tests/
git mv tests/test_context_guardian_probe.py .archive/tests/
git mv tests/test_cron_delivery_normalize.py .archive/tests/
git mv tests/test_cron_payload_lint_delivery_none.py .archive/tests/
git mv tests/test_cron_slo_report.py .archive/tests/
git mv tests/test_cron_slo_report_alert_dedupe.py .archive/tests/
git mv tests/test_incident_lint.py .archive/tests/
git mv tests/test_outbound_dedup.py .archive/tests/
git mv tests/test_progress_ping_delta.py .archive/tests/
git mv tests/test_progress_update_lint.py .archive/tests/
git mv tests/test_rate_limit.py .archive/tests/
git mv tests/test_recurrence_guard.py .archive/tests/
git mv tests/test_reminder_wrapper_guard.py .archive/tests/
git mv tests/test_taskmaster_spawn_guardrails.py .archive/tests/
git mv tests/test_task_worker_delivery_contract.py .archive/tests/
```

#### Step 1.3: Archive dead apps

```bash
mkdir -p .archive/apps
git mv apps/dashboard .archive/apps/dashboard
git mv apps/snapshot-link-signer-dashboard .archive/apps/snapshot-link-signer-dashboard
```

`apps/snapshot-admin/` stays — it's referenced by the live dashboard.

#### Step 1.4: Archive team/ directory

```bash
mkdir -p .archive/team
git mv team/5WHY.md .archive/team/
git mv team/TASKS.md .archive/team/
git mv team/BOTS_README.md .archive/team/
git mv team/DECISIONS.md .archive/team/
git mv team/ORCHESTRATOR.md .archive/team/
git mv team/DELEGATION.md .archive/team/
git mv team/TOOLS.md .archive/team/
git mv team/TASK_LOG.md .archive/team/
git mv team/memory .archive/team/memory
rmdir team
```

Update `AGENTS.md`:
- Line ~196: Remove `team/TOOLS.md` reference or point to skills/
- Line ~241: Remove `team/memory/heartbeat-state.json` reference

Update docs that reference `team/5WHY.md` and `team/TASK_LOG.md` — add a note that these are historical (now in `.archive/team/`). The incident system (`data/incidents/`) and dashboard have replaced them.

#### Step 1.5: Archive dead systemd unit files

```bash
mkdir -p .archive/systemd
git mv infra/host/systemd/dashboard-watchdog.service .archive/systemd/
git mv infra/host/systemd/dashboard-watchdog.timer .archive/systemd/
git mv infra/host/systemd/gateway-degradation-watchdog.service .archive/systemd/
git mv infra/host/systemd/gateway-degradation-watchdog.timer .archive/systemd/
git mv infra/host/systemd/codex-telegram-bot.service .archive/systemd/
git mv infra/host/systemd/claude-telegram-bot.service .archive/systemd/
git mv infra/host/systemd/whatsapp-personal-listener.service .archive/systemd/
git mv infra/host/systemd/housekeeping-instance.service .archive/systemd/
git mv infra/host/systemd/housekeeping-instance.timer .archive/systemd/
git mv infra/host/systemd/openclaw-chromium.service .archive/systemd/
git mv infra/host/systemd/snapshot-link-signer-dashboard.service .archive/systemd/
git mv infra/host/systemd/pnk-arb-bot.service .archive/systemd/
```

These are all marked `expected: dead` in the infrastructure manifest. The manifest entries stay (they document that these services should NOT be running). The unit files move to archive.

**Commit**: "archive dead code: scripts, tests, apps, team, systemd units"

### Phase 2: Reorganize scripts/ into subdirectories

#### Step 2.1: Create subdirectory structure

```bash
mkdir -p scripts/recovery scripts/incidents scripts/townhall scripts/infra scripts/tasks scripts/monitoring
```

#### Step 2.2: Move townhall scripts (self-contained, lowest risk)

```bash
git mv scripts/townhall_mvp_server.py scripts/townhall/server.py
git mv scripts/townhall_adapter.py scripts/townhall/adapter.py
git mv scripts/townhall_bond_schema.py scripts/townhall/bond_schema.py
git mv scripts/townhall_bond_migrate.py scripts/townhall/bond_migrate.py
git mv scripts/townhall_proposal_schema.py scripts/townhall/proposal_schema.py
git mv scripts/townhall_ci_smoke.sh scripts/townhall/ci_smoke.sh
```

Create `scripts/townhall/__init__.py` (empty).

Update all intra-module imports:
- `server.py`: `from townhall_proposal_schema import ...` → `from .proposal_schema import ...`
- `server.py`: `from townhall_bond_schema import ...` → `from .bond_schema import ...`
- `server.py`: `from townhall_adapter import ...` → `from .adapter import ...`
- `adapter.py`: `from townhall_bond_schema import ...` → `from .bond_schema import ...`
- `bond_migrate.py`: `from townhall_bond_schema import ...` → `from .bond_schema import ...`

**Commit**: "move townhall scripts into scripts/townhall/"

#### Step 2.3: Move incident scripts

```bash
git mv scripts/incident.py scripts/incidents/incident.py
git mv scripts/incident.sh scripts/incidents/incident.sh
git mv scripts/incident_ingest.py scripts/incidents/ingest.py
```

Create `scripts/incidents/__init__.py`:
```python
from .incident import append_incident
```

Update callers:
- `infra/host/crontab-drift-check.sh`: path update
- `infra/host/workspace-merge-main.sh`: source path update
- `infra/host/crontab`: `incident_ingest.py` path update
- `infra/host/bootstrap.sh`: same crontab path update

**Commit**: "move incident scripts into scripts/incidents/"

#### Step 2.4: Move recovery scripts

```bash
git mv scripts/recovery_guard.py scripts/recovery/guard.py
git mv scripts/recovery_detectors.py scripts/recovery/detectors.py
git mv scripts/recovery_override.py scripts/recovery/override.py
git mv scripts/recovery_audit_sink.py scripts/recovery/audit_sink.py
git mv scripts/rollback_trigger.py scripts/recovery/rollback_trigger.py
```

Create `scripts/recovery/__init__.py` (empty).

Update `scripts/watchdog.sh`:
- `$WORKSPACE/scripts/recovery_guard.py` → `$WORKSPACE/scripts/recovery/guard.py`
- `$WORKSPACE/scripts/recovery_audit_sink.py` → `$WORKSPACE/scripts/recovery/audit_sink.py`
- source `scripts/incident.sh` → source `scripts/incidents/incident.sh`
- `$WORKSPACE/scripts/incident.py` → `$WORKSPACE/scripts/incidents/incident.py`

Update internal paths in:
- `recovery/override.py`: `GUARD_SCRIPT`, `AUDIT_SCRIPT` paths
- `recovery/rollback_trigger.py`: `GUARD_SCRIPT`, `AUDIT_SCRIPT` paths
- `recovery/audit_sink.py`: `task_log_append.py` subprocess path (update after Step 2.6)

**Commit**: "move recovery scripts into scripts/recovery/"

#### Step 2.5: Move infrastructure scripts

```bash
git mv scripts/infra_drift_reconciler.py scripts/infra/drift_reconciler.py
git mv scripts/infra_provision.py scripts/infra/provision.py
git mv scripts/aws_ssh_recover.sh scripts/infra/aws_ssh_recover.sh
```

Create `scripts/infra/__init__.py` (empty).

Update:
- `infra/host/systemd/infra-drift-reconciler.service`: `scripts/infra_drift_reconciler.py` → `scripts/infra/drift_reconciler.py`
- `drift_reconciler.py`: `from incident import append_incident` → `sys.path.insert(0, str(SCRIPTS_DIR))` + `from incidents import append_incident`

**Commit**: "move infra scripts into scripts/infra/"

#### Step 2.6: Move task lifecycle scripts

```bash
git mv scripts/task_state_export.py scripts/tasks/state_export.py
git mv scripts/task_state_export_writer.py scripts/tasks/state_export_writer.py
git mv scripts/task_log_append.py scripts/tasks/log_append.py
git mv scripts/task_update.py scripts/tasks/update.py
git mv scripts/task_daily_summary.py scripts/tasks/daily_summary.py
git mv scripts/delegate.py scripts/tasks/delegate.py
git mv scripts/tasks.py scripts/tasks/query.py
```

Create `scripts/tasks/__init__.py` (empty).

Update:
- `scripts/dashboard/config.py`: `EXPORTER` and `TASK_LOG_APPEND` paths
- `scripts/recovery/audit_sink.py`: `task_log_append.py` subprocess path

**Commit**: "move task lifecycle scripts into scripts/tasks/"

#### Step 2.7: Move monitoring scripts

```bash
git mv scripts/watchdog.sh scripts/monitoring/watchdog.sh
git mv scripts/session_delivery_guard.py scripts/monitoring/session_delivery_guard.py
```

Update:
- `infra/host/systemd/colony-watchdog.service`: path update
- `infra/host/crontab`: `session_delivery_guard.py` path update
- `infra/host/bootstrap.sh`: same crontab path update
- `monitoring/session_delivery_guard.py`: `INCIDENT_SCRIPT` path → `scripts/incidents/incident.py`

**Commit**: "move monitoring scripts into scripts/monitoring/"

### Phase 3: Co-locate Tests

#### Step 3.1: Move recovery tests

```bash
mkdir -p scripts/recovery/tests
# From scripts/tests/
git mv scripts/tests/test_recovery_guard.py scripts/recovery/tests/test_guard.py
git mv scripts/tests/test_recovery_detectors.py scripts/recovery/tests/test_detectors.py
git mv scripts/tests/test_recovery_override.py scripts/recovery/tests/test_override.py
git mv scripts/tests/test_recovery_audit_sink.py scripts/recovery/tests/test_audit_sink.py
git mv scripts/tests/test_rollback_trigger_recovery_audit.py scripts/recovery/tests/test_rollback_trigger_audit.py
git mv scripts/tests/test_gateway_restart_recovery_audit.py scripts/recovery/tests/test_gateway_restart_audit.py
git mv scripts/tests/test_watchdog_recovery_integration.py scripts/recovery/tests/test_watchdog_integration.py
# From tests/integration/
git mv tests/integration/recovery/test_rollback_trigger.py scripts/recovery/tests/test_rollback_integration.py
```

Create `scripts/recovery/tests/__init__.py` (empty).

Create `scripts/recovery/tests/conftest.py`:
```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # scripts/
```

Update imports in each test file:
- `from recovery_guard import ...` → `from recovery.guard import ...`
- `from recovery_detectors import ...` → `from recovery.detectors import ...`
- etc.

#### Step 3.2: Move townhall tests

```bash
mkdir -p scripts/townhall/tests
git mv scripts/tests/test_townhall_adapter.py scripts/townhall/tests/test_adapter.py
git mv scripts/tests/test_townhall_adapter_canonical_bonds.py scripts/townhall/tests/test_adapter_canonical_bonds.py
git mv scripts/tests/test_townhall_bond_schema.py scripts/townhall/tests/test_bond_schema.py
git mv scripts/tests/test_townhall_bond_migration.py scripts/townhall/tests/test_bond_migration.py
git mv scripts/tests/test_townhall_proposal_schema.py scripts/townhall/tests/test_proposal_schema.py
git mv scripts/tests/test_townhall_action_endpoints.py scripts/townhall/tests/test_action_endpoints.py
```

Create `scripts/townhall/tests/__init__.py` + `conftest.py` (same pattern).

Update imports:
- `from townhall_adapter import ...` → `from townhall.adapter import ...`
- etc.

#### Step 3.3: Move dashboard tests

```bash
mkdir -p scripts/dashboard/tests
git mv tests/test_task_dashboard_terminal_marker.py scripts/dashboard/tests/test_terminal_marker.py
git mv tests/test_task_dashboard_memory_tab_layout.py scripts/dashboard/tests/test_memory_tab_layout.py
git mv tests/test_task_dashboard_overview_status_cards_links.py scripts/dashboard/tests/test_overview_status_cards.py
git mv tests/test_task_state_export_actor_type.py scripts/dashboard/tests/test_state_export_actor_type.py
git mv tests/run_task_dashboard_terminal_marker_check.py scripts/dashboard/tests/run_terminal_marker_check.py
```

Create `scripts/dashboard/tests/__init__.py` + `conftest.py`.

Update imports:
- `from scripts.task_dashboard_server import ...` → `from dashboard.views import ...` (or appropriate module)

#### Step 3.4: Clean up empty directories

```bash
# scripts/tests/ should now be empty
rmdir scripts/tests 2>/dev/null || true
# tests/ should now be empty
rm -rf tests/__pycache__
rmdir tests/integration/recovery tests/integration tests 2>/dev/null || true
```

**Commit**: "co-locate tests with source modules"

### Phase 4: Update Systemd, Cron, and Verify

#### Step 4.1: Update systemd units

```bash
# colony-watchdog.service: update ExecStart path
# infra-drift-reconciler.service: update ExecStart path
```

Then:
```bash
systemctl --user daemon-reload
```

#### Step 4.2: Update crontab

Edit `infra/host/crontab`:
```
*/2 * * * * .venv/bin/python scripts/incidents/ingest.py 2>/dev/null
*/5 * * * * /usr/bin/python3 scripts/monitoring/session_delivery_guard.py 2>/dev/null
```

Install updated crontab:
```bash
crontab infra/host/crontab
```

#### Step 4.3: Update infrastructure manifest

Update the drift reconciler comment on line 4 and any script path references.

#### Step 4.4: Verify

```bash
# Run all co-located tests
cd /home/ubuntu/.openclaw/workspace
python3 -m pytest scripts/recovery/tests/ -v
python3 -m pytest scripts/townhall/tests/ -v
python3 -m pytest scripts/dashboard/tests/ -v

# Verify services
systemctl --user restart colony-watchdog
systemctl --user restart infra-drift-reconciler 2>/dev/null || true
sudo systemctl restart task-dashboard

# Verify cron scripts
python3 scripts/incidents/ingest.py
python3 scripts/monitoring/session_delivery_guard.py

# Verify watchdog
bash scripts/monitoring/watchdog.sh --dry-run 2>&1 | head -20

# Verify incident.py CLI
python3 scripts/incidents/incident.py --severity info --category unexpected-behavior --summary "reorg test" --dry-run 2>&1
```

**Commit**: "update systemd units, crontab, and manifest for reorg"

## Execution Order Summary

| Phase | Step | Risk | Reversible |
|-------|------|------|-----------|
| **Phase 1** | Archive dead scripts | Zero | Yes (git mv back) |
| | Archive dead tests | Zero | Yes |
| | Archive dead apps | Zero | Yes |
| | Archive team/ | Low (AGENTS.md refs) | Yes |
| | Archive dead systemd units | Zero | Yes |
| **Phase 2** | Move townhall | Low (self-contained) | Yes |
| | Move incidents | Medium (many callers) | Yes |
| | Move recovery | Medium (watchdog callers) | Yes |
| | Move infrastructure | Low (1 systemd unit) | Yes |
| | Move task lifecycle | Low (dashboard config) | Yes |
| | Move monitoring | Medium (systemd + cron) | Yes |
| **Phase 3** | Co-locate tests | Low (no runtime impact) | Yes |
| **Phase 4** | Update systemd + cron | Medium (live services) | Yes |
| | Verify | Zero | N/A |

Each phase should be a separate commit. Phase 1 can be done independently. Phases 2-4 should be done in one session.

## Scripts Staying at Root (and Why)

| Script | Reason |
|--------|--------|
| `auth_gate.py` | Standalone HTTP server, systemd unit |
| `openclaw-mcp-server.mjs` | Standalone MCP server, 1 file |
| `gateway-restart` | Standalone shell script |
| `ci_bootstrap.sh` | CI entry point |
| `usage_ingest.py` | Standalone cron job, no related files |
| `library.py` | Standalone CLI tool, 1 file |
| `browser_relay_aws_mac_audit.py` | Standalone audit utility |
| `browser_relay_token_repair.py` | Standalone repair utility |
| `rpc_health_monitor.py` | Standalone monitor |
| `mcp-config.json` | MCP server config |
| `task_dashboard_server.py` | 7-line shim for systemd |

## What This Does NOT Change

- No script behavior changes (pure file moves + import updates)
- No new dependencies
- No API contract changes
- Systemd unit paths updated but behavior identical
- Cron job paths updated but behavior identical
- `core/` (taskcore) completely untouched
- `data/` directory untouched
- `agents/` directory untouched
- `infra/infrastructure-manifest.yaml` entries stay (dead services documented)

## Dependency Between This Plan and Others

| Related Plan | Interaction |
|-------------|-------------|
| **Incident Emitter Consolidation** | If done first, `incident.mjs` is already deleted. If done after, archive it in Phase 1. Either order works. |
| **Recovery Guard Extraction** (T881) | Creates `recovery_guard_core.py`. After this reorg, it would be `scripts/recovery/guard_core.py`. Either order works. |
| **Dashboard Architecture** | Already done (`scripts/dashboard/` exists). No conflict. |
| **Root Directory Cleanup** | Independent — cleans workspace root, not scripts/. |
| **Workspace Paths Centralization** | If done first, script-reference paths update only `workspace_paths.py`. If done after, `workspace_paths.py` uses post-reorg paths. **Recommended: do paths centralization first.** |

## Risk

**Medium-low overall.** Phase 1 (archiving) is zero risk. Phase 2-3 (moves) is mechanical but touches live callers. Phase 4 (systemd/cron) is the highest-risk moment — live services reference old paths until updated.

**Highest-risk callers:**
1. **Watchdog** (runs every 2 min, references 5+ scripts) — if paths wrong, monitoring stops
2. **Crontab** (incident_ingest runs every 2 min) — if path wrong, incident DB stops updating
3. **Infra-drift-reconciler systemd unit** — if ExecStart path wrong, drift detection stops

**Mitigation**: Do Phases 2-4 in a single session. Update all callers immediately after each move. Restart services and verify within the same session. The workspace-autocommit timer saves progress every 60s.

## What Gets Deleted vs. Archived

| Category | Count | Action |
|----------|-------|--------|
| Dead scripts in `scripts/` | 6 files | → `.archive/scripts/` |
| Dead tests in `tests/` | 17 files | → `.archive/tests/` |
| Dead app (`apps/dashboard/`) | 1 directory | → `.archive/apps/dashboard/` |
| Dead app (`apps/snapshot-link-signer-dashboard/`) | 1 directory | → `.archive/apps/snapshot-link-signer-dashboard/` |
| Stale team directory | 10 files + `memory/` | → `.archive/team/` |
| Dead systemd units | 12 unit files | → `.archive/systemd/` |
| **Total archived** | **~46 files** | All in `.archive/` |
| **Nothing is deleted** | | Everything preserved in git history + `.archive/` |

## Estimated Effort

| Phase | Step | Effort |
|-------|------|--------|
| **Phase 1** | Archive dead scripts | 5 min |
| | Archive dead tests | 5 min |
| | Archive dead apps | 3 min |
| | Archive team/ + update AGENTS.md | 10 min |
| | Archive dead systemd units | 5 min |
| **Phase 2** | Move townhall + fix imports | 15 min |
| | Move incidents + fix callers | 15 min |
| | Move recovery + fix callers | 10 min |
| | Move task lifecycle + fix callers | 15 min |
| | Move infrastructure + fix callers | 10 min |
| | Move monitoring + fix callers | 10 min |
| **Phase 3** | Co-locate tests + fix imports | 25 min |
| **Phase 4** | Update systemd + cron + manifest | 10 min |
| | Verify everything | 15 min |
| **Total** | | **~2.5 hours** |
