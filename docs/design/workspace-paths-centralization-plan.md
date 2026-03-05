# Workspace Paths Centralization Plan

## Current State

### Problem 1: Workspace Root Discovery (5 Different Mechanisms)

Every script independently discovers the workspace root directory. There are 5 different patterns in active use:

| Pattern | Files using it | Example |
|---------|---------------|---------|
| `Path(os.environ.get("OPENCLAW_STATE_DIR", f"{os.environ['HOME']}/.openclaw/workspace"))` | 7 Python scripts | `incident.py`, `incident_ingest.py`, `recovery_audit_sink.py`, `usage_ingest.py`, `task_daily_summary.py` |
| `Path(__file__).resolve().parents[1]` | 8 Python scripts | `task_update.py`, `task_log_append.py`, `delegate.py`, `tasks.py`, `library.py`, `townhall_mvp_server.py` |
| `Path("/home/ubuntu/.openclaw/workspace")` (hardcoded) | 3 Python files | `dashboard/config.py`, `task_state_export.py`, `task_state_export_writer.py` |
| `process.env.OPENCLAW_STATE_DIR \|\| \`${process.env.HOME}/.openclaw/workspace\`` | 4 JavaScript files | `openclaw-mcp-server.mjs`, `incident.mjs`, `task-executor.mjs`, `task-prompt-builder.mjs` |
| `${OPENCLAW_STATE_DIR:-$HOME/.openclaw/workspace}` | 4 Bash files | `watchdog.sh`, `incident.sh`, `aws_ssh_recover.sh` |
| `envStr("WORKSPACE_DIR", envStr("OPENCLAW_STATE_DIR", ...))` | 1 TypeScript file | `core/middle/config.ts` (also accepts `WORKSPACE_DIR`) |

Two scripts also accept the `OPENCLAW_STATE_DIR` env var *or* fall back to `__file__` parent traversal:
```python
WORKSPACE = Path(os.environ.get("OPENCLAW_STATE_DIR") or Path(__file__).resolve().parents[1]).resolve()
```
This is `recovery_override.py` and `rollback_trigger.py` — the most defensive pattern.

### Problem 2: Data File Paths (44 Unique Paths, No Registry)

The `data/` directory contains 44 distinct file paths referenced across the codebase. Each is constructed independently by every script that needs it:

```python
# In dashboard/config.py:
STATE = ROOT / "data/task-dashboard/state.json"

# In task_state_export.py:
OUT = ROOT / "data/task-dashboard/state.json"

# In watchdog.sh:
TASKS_FILE="$WORKSPACE/data/task-dashboard/state.json"

# In core/middle/config.ts:
runtimeFile: `${workspaceDir}/data/task-dashboard/executor_runtime.json`
```

The same file (`data/task-dashboard/state.json`) is referenced by constructing the path from scratch in at least 4 places across 3 languages. If this file moves (e.g., to `data/taskcore/state.json`), every reference must be found and updated manually.

### Problem 3: Cross-Script Path References

Scripts reference other scripts by constructing filesystem paths:

```python
# recovery_override.py:
GUARD_SCRIPT = SCRIPTS_DIR / "recovery_guard.py"
AUDIT_SCRIPT = SCRIPTS_DIR / "recovery_audit_sink.py"

# task_update.py:
TASK_LOG_APPEND = Path(__file__).resolve().parent / "task_log_append.py"

# dashboard/config.py:
EXPORTER = ROOT / "scripts/task_state_export.py"
TASK_LOG_APPEND = ROOT / "scripts/task_log_append.py"
```

The scripts reorganization (Item 5) will break every one of these. If paths were centralized, the reorganization would only need to update one file.

### Problem 4: Non-Workspace Paths Are Also Scattered

Several scripts reference paths outside the workspace, also without centralization:

| Path | Referenced by |
|------|--------------|
| `~/.openclaw/agents/` | `session_delivery_guard.py`, `dashboard/config.py` |
| `~/.openclaw/cron/jobs.json` | `dashboard/config.py` |
| `~/.openclaw/cron/runs/` | `dashboard/config.py` |
| `~/.claude/projects/` | `dashboard/config.py` |
| `~/.openclaw/journal` | `core/middle/config.ts` |
| `/tmp/taskcore-worktrees/` | `core/middle/config.ts` |

## Complete Data File Inventory

### data/task-dashboard/ (14 files)

| File | Writers | Readers |
|------|---------|---------|
| `state.json` | taskcore `state-export.ts` | dashboard `queries.py`, watchdog, task_state_export |
| `state.lastgood.json` | taskcore `state-export.ts` | dashboard `queries.py` |
| `taskcore-state.json` | taskcore `state-export.ts` | dashboard `queries.py` |
| `agent_map.json` | dispatcher `dispatcher.ts` | dashboard `queries.py` |
| `events.jsonl` | dashboard `actions.py` | dashboard `queries.py` |
| `task_meta.json` | dashboard `actions.py` | dashboard `queries.py` |
| `exporter-heartbeat.json` | `task_state_export_writer.py` | dashboard `queries.py` |
| `startup_health.json` | dashboard `actions.py` | dashboard `queries.py` |
| `executor_runtime.json` | dispatcher, state-export | dashboard `queries.py`, `dashboard-api.ts` |
| `task_run_lifecycle.jsonl` | dispatcher | dashboard `queries.py` |
| `slo.json` | watchdog SLO probe | task_state_export |
| `faosale_snapshot.json` | task_state_export | dashboard `queries.py` |
| `watchdog_state.json` | watchdog | dashboard |
| `workstream-triage-lastcheck.json` | dashboard | dashboard |

### data/incidents/ (3 files)

| File | Writers | Readers |
|------|---------|---------|
| `YYYY-MM-DD.jsonl` | `incident.py`, `incident.mjs`, `incident.sh`, `dispatcher.ts` | `incident_ingest.py` |
| `incidents.db` | `incident_ingest.py` | dashboard `queries.py`, `dashboard-api.ts` |
| `.ingest_bookmarks.json` | `incident_ingest.py` | `incident_ingest.py` |

### data/recovery/ (4 files)

| File | Writers | Readers |
|------|---------|---------|
| `watchdog-recovery-state.json` | `recovery_guard.py` | `recovery_guard.py`, watchdog, `recovery_override.py` |
| `watchdog-actions.jsonl` | watchdog | `recovery_audit_sink.py` |
| `override-state.json` | `recovery_override.py` | `recovery_override.py` |
| `rollback-state.json` | `rollback_trigger.py` | `rollback_trigger.py` |

### data/sessions/ (2 files)

| File | Writers | Readers |
|------|---------|---------|
| `tags.json` | dashboard `actions.py` | dashboard `queries.py`, `task_state_export.py` |
| `archive.json` | `task_state_export.py` | `task_state_export.py` |

### data/lane-runtime/ (3 files)

| File | Writers | Readers |
|------|---------|---------|
| `leases.json` | (legacy lane system) | dashboard `queries.py` |
| `run_task_map.jsonl` | (legacy lane system) | dashboard `queries.py` |
| `worker_envelope_guard_state.json` | (legacy lane system) | dashboard `queries.py` |

### data/ root level (7 files)

| File | Writers | Readers |
|------|---------|---------|
| `taskcore.lock` | taskcore daemon | taskcore daemon |
| `taskcore.db` | taskcore (SQLite backend) | taskcore |
| `telegram_mtproto.session` | MTProto setup | MTProto reader |
| `telegram-directory.json` | manual | dashboard, `dashboard-api.ts` |
| `safe_mode.json` | safe mode scripts | dashboard `queries.py` |
| `cron-health.json` | cron system | `task_state_export.py` |
| `model-skip-list.json` | dashboard | dashboard |

### data/taskcore/ (event log directory)

| Pattern | Writers | Readers |
|---------|---------|---------|
| `events-*.jsonl` | taskcore JSONL persistence | taskcore JSONL persistence |
| `snapshot-*.json` | taskcore JSONL persistence | taskcore JSONL persistence |

### Other data/ subdirectories

| Directory | Contents | Access |
|-----------|----------|--------|
| `data/host-health/` | `probes.json`, `concurrency_state.json`, `adaptive_concurrency_state.json` | Various monitors ↔ `task_state_export.py` |
| `data/host-safety/` | Host safety state files | Host safety scripts (archived) |
| `data/monitoring/` | `allowlist-guard-state.json`, `expected-telegram-allowlist.json` | Monitoring scripts |
| `data/townhall-mvp/` | `proposals.json`, `bonds.json`, `bonds.canonical.json`, `arb-id-map.json` | Townhall server |
| `data/usage/` | `usage.db`, bookmarks | `usage_ingest.py` |
| `data/control/` | `pause_new_tasks.json` | Dashboard, taskcore |
| `data/worker_kick/` | `outcomes.jsonl` | Legacy worker ↔ dashboard |
| `data/library/` | `catalog.db`, schemas, reading list | `library.py` |

## Solution: `scripts/workspace_paths.py` + Convention

### Design Principles

1. **One file, one language (Python), all paths.** Python is the lingua franca — every Bash script can call `python3 scripts/workspace_paths.py --json` to get paths. TypeScript reads the same paths via its own `config.ts` (which already centralizes taskcore paths).

2. **No framework, no magic.** Just a module with constants and a few functions. No dependency injection, no registries, no config files to parse. Import and use.

3. **Backwards compatible.** Existing scripts can adopt gradually. The old inline path construction still works; the centralized module is the *preferred* way, not the *only* way.

4. **CLI mode for non-Python callers.** `python3 scripts/workspace_paths.py --json` dumps all paths as JSON. Bash scripts can source this once.

### Part 1: Create `scripts/workspace_paths.py`

```python
#!/usr/bin/env python3
"""Centralized workspace path definitions.

Single source of truth for all file paths in the colony workspace.

Usage (Python):
    from workspace_paths import ws

    ws.root                          # Path("/home/ubuntu/.openclaw/workspace")
    ws.state_json                    # data/task-dashboard/state.json
    ws.incidents_dir                 # data/incidents/
    ws.recovery_guard_state          # data/recovery/watchdog-recovery-state.json

Usage (CLI — for Bash scripts):
    eval "$(python3 scripts/workspace_paths.py --shell)"
    echo "$WS_STATE_JSON"

Usage (CLI — for JavaScript/other):
    python3 scripts/workspace_paths.py --json | jq .state_json
"""

from __future__ import annotations
import json
import os
import sys
from pathlib import Path


def _resolve_root() -> Path:
    """Resolve workspace root via env var, __file__ traversal, or hardcoded fallback."""
    env = os.environ.get("OPENCLAW_STATE_DIR") or os.environ.get("WORKSPACE_DIR")
    if env:
        return Path(env).resolve()
    # If this file is at scripts/workspace_paths.py, root is parent
    candidate = Path(__file__).resolve().parents[1]
    if (candidate / "AGENTS.md").exists():
        return candidate
    # Hardcoded fallback
    return Path(os.environ["HOME"]) / ".openclaw" / "workspace"


class WorkspacePaths:
    """All workspace paths as properties. Constructed once, immutable."""

    def __init__(self, root: Path | None = None):
        self.root = root or _resolve_root()

    # -- Workspace root shortcuts --
    @property
    def scripts_dir(self) -> Path:
        return self.root / "scripts"

    @property
    def data_dir(self) -> Path:
        return self.root / "data"

    @property
    def logs_dir(self) -> Path:
        return self.root / "logs"

    @property
    def agents_dir(self) -> Path:
        return self.root / "agents"

    @property
    def credentials_dir(self) -> Path:
        return self.root / "credentials"

    @property
    def infra_dir(self) -> Path:
        return self.root / "infra"

    # -- Task dashboard data files --
    @property
    def state_json(self) -> Path:
        return self.data_dir / "task-dashboard" / "state.json"

    @property
    def state_lastgood_json(self) -> Path:
        return self.data_dir / "task-dashboard" / "state.lastgood.json"

    @property
    def taskcore_state_json(self) -> Path:
        return self.data_dir / "task-dashboard" / "taskcore-state.json"

    @property
    def agent_map_json(self) -> Path:
        return self.data_dir / "task-dashboard" / "agent_map.json"

    @property
    def dashboard_events_jsonl(self) -> Path:
        return self.data_dir / "task-dashboard" / "events.jsonl"

    @property
    def task_meta_json(self) -> Path:
        return self.data_dir / "task-dashboard" / "task_meta.json"

    @property
    def exporter_heartbeat_json(self) -> Path:
        return self.data_dir / "task-dashboard" / "exporter-heartbeat.json"

    @property
    def startup_health_json(self) -> Path:
        return self.data_dir / "task-dashboard" / "startup_health.json"

    @property
    def executor_runtime_json(self) -> Path:
        return self.data_dir / "task-dashboard" / "executor_runtime.json"

    @property
    def lifecycle_jsonl(self) -> Path:
        return self.data_dir / "task-dashboard" / "task_run_lifecycle.jsonl"

    @property
    def slo_json(self) -> Path:
        return self.data_dir / "task-dashboard" / "slo.json"

    @property
    def faosale_snapshot_json(self) -> Path:
        return self.data_dir / "task-dashboard" / "faosale_snapshot.json"

    @property
    def dashboard_watchdog_state_json(self) -> Path:
        return self.data_dir / "task-dashboard" / "watchdog_state.json"

    @property
    def pause_new_tasks_json(self) -> Path:
        return self.data_dir / "control" / "pause_new_tasks.json"

    # -- Incidents --
    @property
    def incidents_dir(self) -> Path:
        return self.data_dir / "incidents"

    @property
    def incidents_db(self) -> Path:
        return self.incidents_dir / "incidents.db"

    @property
    def incidents_bookmarks(self) -> Path:
        return self.incidents_dir / ".ingest_bookmarks.json"

    # -- Recovery --
    @property
    def recovery_dir(self) -> Path:
        return self.data_dir / "recovery"

    @property
    def recovery_guard_state(self) -> Path:
        return self.recovery_dir / "watchdog-recovery-state.json"

    @property
    def recovery_actions_log(self) -> Path:
        return self.recovery_dir / "watchdog-actions.jsonl"

    @property
    def recovery_audit_failures(self) -> Path:
        return self.recovery_dir / "audit-failures.jsonl"

    @property
    def override_state(self) -> Path:
        return self.recovery_dir / "override-state.json"

    @property
    def rollback_state(self) -> Path:
        return self.recovery_dir / "rollback-state.json"

    # -- Sessions --
    @property
    def session_tags_json(self) -> Path:
        return self.data_dir / "sessions" / "tags.json"

    @property
    def session_archive_json(self) -> Path:
        return self.data_dir / "sessions" / "archive.json"

    # -- Taskcore --
    @property
    def taskcore_db(self) -> Path:
        return self.data_dir / "taskcore.db"

    @property
    def taskcore_lock(self) -> Path:
        return self.data_dir / "taskcore.lock"

    @property
    def taskcore_event_log_dir(self) -> Path:
        return self.data_dir / "taskcore"

    # -- Host health --
    @property
    def host_health_probes(self) -> Path:
        return self.data_dir / "host-health" / "probes.json"

    @property
    def concurrency_state(self) -> Path:
        return self.data_dir / "host-health" / "concurrency_state.json"

    @property
    def adaptive_concurrency_state(self) -> Path:
        return self.data_dir / "host-health" / "adaptive_concurrency_state.json"

    # -- Monitoring --
    @property
    def safe_mode_state(self) -> Path:
        return self.data_dir / "safe_mode.json"

    @property
    def cron_health_json(self) -> Path:
        return self.data_dir / "cron-health.json"

    @property
    def telegram_directory_json(self) -> Path:
        return self.data_dir / "telegram-directory.json"

    # -- Lane runtime (legacy) --
    @property
    def lane_leases_json(self) -> Path:
        return self.data_dir / "lane-runtime" / "leases.json"

    @property
    def lane_run_map_jsonl(self) -> Path:
        return self.data_dir / "lane-runtime" / "run_task_map.jsonl"

    @property
    def worker_envelope_guard_state(self) -> Path:
        return self.data_dir / "lane-runtime" / "worker_envelope_guard_state.json"

    @property
    def worker_kick_outcomes(self) -> Path:
        return self.data_dir / "worker_kick" / "outcomes.jsonl"

    # -- Townhall --
    @property
    def townhall_dir(self) -> Path:
        return self.data_dir / "townhall-mvp"

    # -- Usage --
    @property
    def usage_db(self) -> Path:
        return self.data_dir / "usage" / "usage.db"

    # -- Library --
    @property
    def library_db(self) -> Path:
        return self.data_dir / "library" / "catalog.db"

    # -- Logs --
    @property
    def watchdog_log(self) -> Path:
        return self.logs_dir / "watchdog.log"

    @property
    def dashboard_log(self) -> Path:
        return self.logs_dir / "dashboard-server.log"

    @property
    def exporter_stderr_log(self) -> Path:
        return self.logs_dir / "exporter-stderr.log"

    # -- Script references (used by scripts calling other scripts) --
    @property
    def script_incident_py(self) -> Path:
        return self.scripts_dir / "incident.py"

    @property
    def script_task_log_append(self) -> Path:
        return self.scripts_dir / "task_log_append.py"

    @property
    def script_task_state_export(self) -> Path:
        return self.scripts_dir / "task_state_export.py"

    @property
    def script_recovery_guard(self) -> Path:
        return self.scripts_dir / "recovery_guard.py"

    @property
    def script_recovery_audit_sink(self) -> Path:
        return self.scripts_dir / "recovery_audit_sink.py"

    # -- External (outside workspace) --
    @property
    def openclaw_agents_dir(self) -> Path:
        return Path(os.environ["HOME"]) / ".openclaw" / "agents"

    @property
    def openclaw_cron_jobs(self) -> Path:
        return Path(os.environ["HOME"]) / ".openclaw" / "cron" / "jobs.json"

    @property
    def openclaw_cron_runs(self) -> Path:
        return Path(os.environ["HOME"]) / ".openclaw" / "cron" / "runs"

    @property
    def claude_projects_dir(self) -> Path:
        return Path(os.environ["HOME"]) / ".claude" / "projects"

    @property
    def secrets_env(self) -> Path:
        return self.infra_dir / "secrets" / "env" / "secrets.env"

    # -- Agent registry --
    @property
    def agent_registry_json(self) -> Path:
        return self.agents_dir / "registry.json"

    # -- Credentials --
    @property
    def telegram_allowlist(self) -> Path:
        return self.credentials_dir / "telegram-allowFrom.json"

    @property
    def dashboard_users(self) -> Path:
        return self.credentials_dir / "dashboard-users.json"

    def to_dict(self) -> dict[str, str]:
        """Export all paths as a flat dict (str → str) for JSON/shell output."""
        result = {}
        for name in dir(self):
            if name.startswith("_") or name in ("root", "to_dict"):
                continue
            val = getattr(self, name)
            if isinstance(val, Path):
                result[name] = str(val)
        return result


# Module-level singleton — import and use directly
ws = WorkspacePaths()


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Workspace path registry")
    parser.add_argument("--json", action="store_true", help="Print all paths as JSON")
    parser.add_argument("--shell", action="store_true", help="Print all paths as shell exports")
    parser.add_argument("--get", type=str, help="Print a single path by name")
    args = parser.parse_args()

    paths = ws.to_dict()

    if args.json:
        json.dump(paths, sys.stdout, indent=2)
        sys.stdout.write("\n")
    elif args.shell:
        for name, val in sorted(paths.items()):
            # Convert snake_case to SCREAMING_SNAKE_CASE with WS_ prefix
            env_name = "WS_" + name.upper()
            print(f'export {env_name}="{val}"')
    elif args.get:
        val = paths.get(args.get)
        if val:
            print(val)
        else:
            print(f"Unknown path: {args.get}", file=sys.stderr)
            sys.exit(1)
    else:
        for name, val in sorted(paths.items()):
            print(f"{name:40s} {val}")


if __name__ == "__main__":
    main()
```

### Part 2: Usage Patterns

#### Python scripts (primary consumers)

Before:
```python
WORKSPACE = Path(os.environ.get("OPENCLAW_STATE_DIR", f"{os.environ['HOME']}/.openclaw/workspace"))
INCIDENTS_DIR = WORKSPACE / "data" / "incidents"
DB_PATH = INCIDENTS_DIR / "incidents.db"
```

After:
```python
from workspace_paths import ws

INCIDENTS_DIR = ws.incidents_dir
DB_PATH = ws.incidents_db
```

The import works because `scripts/` is always on `sys.path` (scripts are run from within the scripts directory or add it explicitly). For scripts in subdirectories (after Item 5 reorganization), the parent `scripts/` dir is already on `sys.path`.

#### Bash scripts

Before:
```bash
WORKSPACE="${OPENCLAW_STATE_DIR:-$HOME/.openclaw/workspace}"
TASKS_FILE="$WORKSPACE/data/task-dashboard/state.json"
RECOVERY_GUARD_STATE_FILE="$WORKSPACE/data/recovery/watchdog-recovery-state.json"
```

After:
```bash
eval "$(python3 "${WORKSPACE:-$HOME/.openclaw/workspace}/scripts/workspace_paths.py" --shell)"
# Now $WS_STATE_JSON, $WS_RECOVERY_GUARD_STATE, etc. are available
```

Or for single-path lookups (avoids eval):
```bash
STATE_JSON="$(python3 scripts/workspace_paths.py --get state_json)"
```

The Bash integration adds ~50ms (Python startup) per sourcing. For `watchdog.sh` (runs every 2 min), this is negligible. The `--shell` output is sourced once at the top of the script.

#### TypeScript (core/middle)

The taskcore already has its own `config.ts` which centralizes its paths. The recommendation is **not** to make TypeScript import from the Python module. Instead:

1. `config.ts` remains the source of truth for taskcore-specific paths
2. Paths that overlap (e.g., `data/task-dashboard/executor_runtime.json`) are defined in both places with the same semantics
3. If a path moves, update both `workspace_paths.py` and `config.ts`

This is pragmatic: the TypeScript and Python codebases are in separate processes with separate deployment. Forcing cross-language path sharing adds complexity without proportional benefit. The Python module covers ~80% of the path references (all Python scripts + Bash via `--shell`).

#### JavaScript (MCP server)

`openclaw-mcp-server.mjs` can either:
- Keep its own `WORKSPACE` const (it only constructs ~3 paths), or
- Shell out to `workspace_paths.py --json` at startup and cache the result

Given that the MCP server constructs very few paths, keeping inline construction is acceptable. Document the canonical path names as comments.

### Part 3: Dashboard Config Migration

`scripts/dashboard/config.py` is the biggest consumer — 30+ path constants. The migration is straightforward:

Before (`config.py`):
```python
ROOT = Path("/home/ubuntu/.openclaw/workspace")
STATE = ROOT / "data/task-dashboard/state.json"
STATE_LASTGOOD = ROOT / "data/task-dashboard/state.lastgood.json"
EXPORTER = ROOT / "scripts/task_state_export.py"
TASK_LOG_APPEND = ROOT / "scripts/task_log_append.py"
EVENTS = ROOT / "data/task-dashboard/events.jsonl"
# ... 25 more
```

After (`config.py`):
```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from workspace_paths import ws

ROOT = ws.root
STATE = ws.state_json
STATE_LASTGOOD = ws.state_lastgood_json
EXPORTER = ws.script_task_state_export
TASK_LOG_APPEND = ws.script_task_log_append
EVENTS = ws.dashboard_events_jsonl
# ... etc.
```

The variable names in `config.py` stay the same (they're used by `queries.py`, `views.py`, `actions.py`). Only the right-hand side changes. Zero downstream impact.

### Part 4: Interaction with Scripts Reorganization (Item 5)

If Item 5 (scripts reorganization) happens first:
- Script-reference paths (`script_incident_py`, `script_recovery_guard`, etc.) point to the new locations
- Data paths don't change (data files don't move)

If this plan happens first:
- Script-reference paths point to current locations
- When Item 5 executes, update `workspace_paths.py` only — all consumers inherit the change automatically

**Recommendation**: Do this plan first. It makes Item 5 significantly easier because the reorganization only needs to update `workspace_paths.py` instead of hunting down every inline path construction.

### Part 5: Recovery Guard Interaction (Item 2)

The recovery guard currently takes its state file path as a CLI argument:
```bash
python3 scripts/recovery_guard.py decide --state-file "$RECOVERY_GUARD_STATE_FILE" ...
```

After this plan, watchdog.sh sources paths via `--shell`:
```bash
eval "$(python3 scripts/workspace_paths.py --shell)"
python3 scripts/recovery_guard.py decide --state-file "$WS_RECOVERY_GUARD_STATE" ...
```

The guard script itself (which also constructs `DEFAULT_STATE_FILE`) would import from `workspace_paths`:
```python
from workspace_paths import ws
DEFAULT_STATE_FILE = ws.recovery_guard_state
```

## Implementation Steps

### Step 1: Create `workspace_paths.py`

Write the module with all path properties. Include the CLI mode (`--json`, `--shell`, `--get`).

Verify:
```bash
python3 scripts/workspace_paths.py --json | python3 -m json.tool | head -20
python3 scripts/workspace_paths.py --get state_json
```

### Step 2: Add tests

Create `scripts/tests/test_workspace_paths.py`:

```python
def test_all_paths_are_under_root():
    """Every data/script path should be under ws.root (except external paths)."""
    from workspace_paths import WorkspacePaths
    ws = WorkspacePaths(root=Path("/tmp/test-workspace"))
    d = ws.to_dict()
    external = {"openclaw_agents_dir", "openclaw_cron_jobs", "openclaw_cron_runs",
                "claude_projects_dir"}
    for name, val in d.items():
        if name not in external:
            assert val.startswith("/tmp/test-workspace"), f"{name} = {val}"

def test_custom_root():
    """WorkspacePaths(root=...) should prefix all paths."""
    from workspace_paths import WorkspacePaths
    ws = WorkspacePaths(root=Path("/opt/workspace"))
    assert str(ws.state_json) == "/opt/workspace/data/task-dashboard/state.json"

def test_shell_output():
    """--shell should produce valid bash exports."""
    import subprocess
    result = subprocess.run(["python3", "scripts/workspace_paths.py", "--shell"],
                          capture_output=True, text=True)
    assert result.returncode == 0
    assert "WS_STATE_JSON=" in result.stdout

def test_json_output():
    """--json should produce valid JSON with expected keys."""
    import subprocess, json
    result = subprocess.run(["python3", "scripts/workspace_paths.py", "--json"],
                          capture_output=True, text=True)
    data = json.loads(result.stdout)
    assert "state_json" in data
    assert "incidents_db" in data
```

### Step 3: Migrate `dashboard/config.py`

This is the highest-impact migration — 30+ paths in one file, the most centralized consumer.

Replace all `ROOT / "data/..."` and `ROOT / "scripts/..."` with `ws.*` properties. Keep variable names unchanged so downstream files (`queries.py`, `views.py`, `actions.py`, `server.py`) need zero changes.

Verify: restart dashboard, verify all pages load.

### Step 4: Migrate `task_state_export.py`

Replace the hardcoded `ROOT = Path("/home/ubuntu/.openclaw/workspace")` and all derived paths.

Verify: `python3 scripts/task_state_export.py --write` produces identical output.

### Step 5: Migrate incident scripts

- `incident.py`: Replace `WORKSPACE` and `INCIDENTS_DIR` construction
- `incident_ingest.py`: Replace `WORKSPACE`, `INCIDENTS_DIR`, `DB_PATH`, `BOOKMARKS_PATH`

Verify: `python3 scripts/incident.py --severity info --category unexpected-behavior --summary "test"` works.

### Step 6: Migrate recovery scripts

- `recovery_guard.py`: No data paths inline (takes `--state-file` arg), but could default to `ws.recovery_guard_state`
- `recovery_override.py`: Replace `DEFAULT_STATE_FILE`, `OVERRIDE_STATE_FILE`, `OVERRIDE_LOG_FILE`, `GUARD_SCRIPT`, `AUDIT_SCRIPT`
- `rollback_trigger.py`: Replace `OVERRIDE_STATE_FILE`, `ROLLBACK_STATE_FILE`, `ROLLBACK_LOG_FILE`, `GUARD_SCRIPT`, `AUDIT_SCRIPT`
- `recovery_audit_sink.py`: Replace `WORKSPACE` and derived paths

Verify: `python3 scripts/recovery_guard.py status` works.

### Step 7: Migrate remaining scripts

Lower-priority migrations — each script replaces 1-3 inline path constructions:

- `task_log_append.py`
- `task_update.py`
- `delegate.py`
- `tasks.py`
- `usage_ingest.py`
- `session_delivery_guard.py`
- `task_daily_summary.py`
- `library.py`
- `infra_drift_reconciler.py`
- `infra_provision.py`
- `auth_gate.py`
- `townhall_mvp_server.py`
- `task_state_export_writer.py`

### Step 8: Add Bash integration to watchdog.sh

Add near the top of `watchdog.sh`:
```bash
# Source centralized paths
if [[ -f "${WORKSPACE}/scripts/workspace_paths.py" ]]; then
    eval "$(python3 "${WORKSPACE}/scripts/workspace_paths.py" --shell 2>/dev/null)" || true
fi
# Fallback (if workspace_paths.py is unavailable)
TASKS_FILE="${WS_STATE_JSON:-$WORKSPACE/data/task-dashboard/state.json}"
```

The fallback ensures watchdog never breaks even if `workspace_paths.py` has a syntax error.

### Step 9: Document

Add a section to `AGENTS.md` or a `docs/reference/workspace-paths.md` explaining:
- Where paths are defined (single source of truth)
- How to add a new data file path
- How to use from Python, Bash, and JavaScript

## What This Does NOT Change

- No file moves (data files stay where they are)
- No behavior changes (same paths, same semantics)
- No new dependencies
- No changes to taskcore TypeScript (it keeps its own `config.ts`)
- No changes to systemd units or crontab
- Existing inline path construction still works (gradual migration)

## What This Enables

1. **Item 5 (scripts reorganization)** becomes trivial: change script paths in `workspace_paths.py`, all consumers update automatically
2. **Renaming a data file** (e.g., moving `data/safe_mode.json` into `data/control/safe_mode.json`) requires updating one line instead of grep-and-replace across 5+ files
3. **Testing with alternate workspace roots**: `WorkspacePaths(root=Path("/tmp/test"))` makes integration tests hermetic
4. **New scripts** don't need to reinvent path discovery — they just `from workspace_paths import ws`
5. **Audit**: `python3 scripts/workspace_paths.py` shows every data file the system uses in one view

## Risk

**Very low.** This is additive — it creates a new module and optionally migrates consumers. No existing behavior changes. The module is a pure function of the workspace root path.

The only risk is a typo in a property (returning the wrong path), which would cause a runtime error in the migrated consumer. Tests (Step 2) catch this.

The Bash `eval` in watchdog.sh has a fallback, so even if `workspace_paths.py` fails, watchdog continues with hardcoded paths.

## Estimated Effort

| Step | Effort |
|------|--------|
| Create `workspace_paths.py` | 20 min |
| Add tests | 10 min |
| Migrate `dashboard/config.py` | 15 min |
| Migrate `task_state_export.py` | 10 min |
| Migrate incident scripts | 10 min |
| Migrate recovery scripts | 15 min |
| Migrate remaining scripts (13 files) | 30 min |
| Bash integration in `watchdog.sh` | 10 min |
| Documentation | 10 min |
| **Total** | **~2.5 hours** |

## Appendix: Path Discovery Decision Tree

After this plan, the answer to "how do I find a path?" is:

```
Is it a Python script?
  → from workspace_paths import ws; use ws.property_name

Is it a Bash script?
  → eval "$(python3 scripts/workspace_paths.py --shell)"
  → use $WS_PROPERTY_NAME (with fallback)

Is it TypeScript in core/middle?
  → use config.ts (taskcore's own path registry)

Is it JavaScript (MCP server)?
  → use inline WORKSPACE + relative path (only ~3 paths)

Need to add a new data file?
  → add a @property to WorkspacePaths
  → update the consumer
  → done
```
