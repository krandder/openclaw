# Dashboard Architecture Improvement Plan

## Current State

`scripts/task_dashboard_server.py` is a 5,646-line monolith containing ~90 functions in a single file. It handles:

- HTTP routing (25+ GET routes, 5+ POST routes)
- HTML rendering (~2,500 LOC of inline HTML generation)
- Data queries (state.json, incidents.db, sessions, cron health, memory files)
- Task lifecycle operations (status changes, respawns, event logging)
- Session resolution (multi-backend file lookup across CLI and API sessions)
- Export/sync (periodic state export, heartbeat)
- Startup validation (bind probe, Tailscale IP detection)
- Utility functions (timestamp formatting, status normalization, etc.)

The server does NOT hot-reload — requires restart after code changes. This means the split must not change the deployment model (it's still one process, one `python3 task_dashboard_server.py` command).

## Goal

Split into 5 focused modules inside a `scripts/dashboard/` package. No framework changes (stays on `http.server`). No behavior changes. Pure mechanical refactor.

## Target Structure

```
scripts/dashboard/
├── __init__.py          # empty, makes it a package
├── __main__.py          # entry point (python3 -m dashboard or python3 scripts/dashboard/__main__.py)
├── server.py            # HTTP handler class, routing, request dispatch
├── queries.py           # All data reads: state, incidents, sessions, memory, runs
├── views.py             # All HTML rendering functions
├── actions.py           # Write operations: status changes, respawns, event logging
└── config.py            # Constants, paths, status lists, workstream ordering
```

The existing `scripts/task_dashboard_server.py` becomes a thin shim that imports and calls `main()` from the package, preserving the systemd unit path.

## Module Breakdown

### config.py (~120 LOC)

All constants and path definitions. Currently scattered across lines 1-76 of the monolith.

**Move here:**
```python
# Path constants (lines 30-59)
ROOT, EXPORTER, STATE, STATE_LASTGOOD, TASKMASTER, TASK_LOG, TASK_LOG_APPEND,
EVENTS, TASK_META, SESS_TAGS, SYNC, APP_JS, SNAPSHOT_ADMIN_HTML, STARTUP_HEALTH,
LANE_LEASES, LANE_RUN_MAP, WORKER_KICK_OUTCOMES, AGENT_MAP, CRON_JOBS,
WORKER_RUNS_DIR, LEGACY_WORKER_JOB_ID, SAFE_MODE_STATE, HEARTBEAT,
EXPORTER_LOG, WORKER_ENVELOPE_GUARD_STATE, ORCH_SESSIONS, AGENTS_DIR,
CLAUDE_PROJECTS, LIFECYCLE_JSONL, PAUSE_NEW_TASKS_JSON

# Status/workstream constants (lines 62-76)
ALLOWED_STATUS_LIST, ALLOWED_STATUS, WORKSTREAM_ORDER, WORKSTREAM_LABELS, WORKSTREAM_PRIORITY
```

**Also move:**
- `utcnow_iso()`, `utcnow_ms()` — used everywhere, belong in shared config/utils
- `_coerce_int()`, `_safe_int()`, `_coerce_task_id_list()` — generic coercion helpers
- `_format_ts_ms()`, `_format_duration_ms()`, `_format_ms_duration()`, `_format_ms_delta()` — formatting utils
- `_normalize_status()`, `_normalize_workstream_name()`, `_normalize_priority()` — normalization
- `_status_badge_class()`, `_status_to_stage()`, `_status_to_attention_type()` — status mapping

### queries.py (~1,600 LOC)

All read-only data access. No HTML, no HTTP, no side effects.

**Session resolution** (~120 LOC):
- `_resolve_session_file_multibackend()`
- `_resolve_session_via_store()`
- `_try_cli_session_file()`
- `_is_allowed_session_path()`

**State/task queries** (~400 LOC):
- `_read_state_snapshot()`
- `_read_task_state_dict()`
- `_state_meta()`
- `_inject_state_meta()`
- `_taskmaster_metadata_for_state()`
- `_load_taskmaster_index()`
- `load_tasks()`, `find_task()`, `_extract_tasks_list()`
- `_pause_new_tasks_enabled()`
- `load_task_meta()`
- `_read_json_obj()`

**Incident queries** (~80 LOC):
- `_query_incidents()`
- `_incident_stats()`

**Run/lane queries** (~300 LOC):
- `_collect_task_dispatch_runs()`
- `_latest_runs()`
- `_latest_worker_kicks()`
- `_kick_entry_matches_task()`
- `_lane_run_entries()`
- `_task_id_from_lane_path()`
- `_last_lane_run()`
- `_release_lane_for_task()`
- `_lane_claim_active_for_task()`
- `_worker_job_ids()`, `_worker_run_paths()`, `_iter_worker_run_rows()`
- `_worker_cadence_from_state()`

**Task detail/analysis** (~500 LOC):
- `_build_task_detail_payload()`
- `_task_outcome_scoreboard()`
- `_task_looping_detector()`
- `_task_time_progression()`
- `_build_task_relation_maps()`
- `_build_task_tree()`
- `_build_task_breadcrumbs()`
- `_collect_files_for_task()`
- `_format_task_timestamp()`
- `_build_parent_acceptance_items()`
- `_load_parent_children()`
- `_task_status_from_record()`, `_task_is_done()`
- `_child_map_info()`

**Task log queries** (~120 LOC):
- `_task_log_lines()`
- `_task_log_tail()`
- `_task_log_excerpt()`
- `_collect_task_log_entries()`
- `_parse_task_log_entry()`
- `_contains_task_token()`
- `_build_stage_timeline()`

**Session queries** (~100 LOC):
- `_latest_task_run_map_entry()`
- `_latest_task_run_envelope()`
- `_latest_task_spawn_prepared_entry()`
- `_latest_task_session_from_run_map()`
- `_agent_map_session()`
- `_auto_resolve_task_session()`
- `_read_agent_map_entry()`
- `load_session_tags()`

**Memory queries** (~300 LOC):
- `memory_search()`
- `memory_status()`
- `memory_file_read()`
- `_iter_memory_markdown_files()`
- `_memory_file_category()`
- `_find_term_spans()`, `_merge_spans()`, `_count_occurrences()`
- `_memory_path_recency_bonus()`

**Search** (~80 LOC):
- `global_search()`
- `_norm_q()`, `_match()`, `_tail_lines()`

**Export** (~100 LOC):
- `build_export_payload()`
- `_coalesce_status()`
- `_taskcore_status()`
- `_build_workflows_payload()`
- `_build_workstream_payload()`

### views.py (~2,500 LOC)

All HTML generation functions. Pure functions: take data, return strings/bytes. No file I/O, no HTTP.

**Full-page renders:**
- `_render_task_detail_page()` (~400 LOC) — the main task detail page
- Inline HTML string `HTML` (the main dashboard page template, currently a module-level string)

**Component renders:**
- `_render_latest_runs_card_html()`
- `_render_worker_kicks_card_html()`
- `_render_task_gate_strip_html()`
- `_render_task_looping_detector_card()`
- `_render_time_progression_panel_html()`
- `_render_task_tree_html()`
- `_render_child_lane_matrix_html()`
- `_render_acceptance_checklist_html()`
- `_task_outcome_scoreboard_card()`
- `_truncate_for_matrix()`

**Helpers used only by views:**
- `_tab_btn()` (currently nested inside `_render_task_detail_page`)
- `_parse_task_envelope_from_summary()`
- `_parse_selected_task_id_from_summary()`

### actions.py (~500 LOC)

All write operations. Side-effectful functions that mutate state.

**Task state changes:**
- `save_tasks()`
- `save_task_meta()`
- `save_session_tags()`

**Event/log appending:**
- `append_task_log()`
- `append_event()`
- `_append_structured_transition()`
- `_append_agent_map_assignment()`

**Export/sync:**
- `run_export()`
- `run_sync()`
- `backup_file()`
- `_write_exporter_heartbeat()`
- `_periodic_export_loop()`

**Startup:**
- `validate_startup_or_exit()`
- `_write_startup_health()`
- `_tailscale_ipv4s()`

### server.py (~700 LOC)

The HTTP handler class and routing. Imports from all other modules.

**Contents:**
- `Handler` class (extends `BaseHTTPRequestHandler`)
  - `_send()`, `_json()`, `_require_token()`
  - `do_GET()` — route dispatch, delegates to queries/views
  - `do_POST()` — route dispatch, delegates to actions
- `main()` — server startup, periodic export thread

**Key change**: The giant `do_GET()` and `do_POST()` methods become dispatchers that call into queries/views/actions:

```python
# Before (monolith):
def do_GET(self):
    if path == "/api/incidents":
        incidents = _query_incidents(...)  # defined 4000 lines above
        self._json(200, incidents)

# After (server.py):
from .queries import query_incidents
from .views import render_task_detail_page

def do_GET(self):
    if path == "/api/incidents":
        incidents = query_incidents(...)
        self._json(200, incidents)
```

The routing logic stays in `server.py`. It just calls functions from other modules instead of calling functions from 4,000 lines above in the same file.

### __main__.py (~10 LOC)

```python
#!/usr/bin/env python3
from .server import main

if __name__ == "__main__":
    main()
```

### task_dashboard_server.py (updated shim, ~10 LOC)

```python
#!/usr/bin/env python3
"""Dashboard server — see scripts/dashboard/ for implementation."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from dashboard.server import main
main()
```

Preserves the systemd unit path (`ExecStart=... scripts/task_dashboard_server.py`).

## Shared State

The monolith has a few module-level mutable variables used across functions:

```python
_EXPORT_LOCK = threading.Lock()         # guards concurrent export runs
_LAST_STATE_BYTES: bytes | None = None  # cached state.json content
_LAST_STATE_TS: float | None = None     # timestamp of last state read
```

These move to `config.py` as module-level state, importable by both `queries.py` and `actions.py`. This is the same pattern as before — just across files instead of within one file.

## Dependency Graph

```
config.py      ← no imports from other dashboard modules
    ↑
queries.py     ← imports config
    ↑
views.py       ← imports config, queries (for data needed during rendering)
    ↑
actions.py     ← imports config, queries (reads before writes)
    ↑
server.py      ← imports config, queries, views, actions
    ↑
__main__.py    ← imports server
```

No circular dependencies. `config.py` is the leaf. `server.py` is the root.

## Migration Steps

### Step 1: Create package structure

```bash
mkdir -p scripts/dashboard
touch scripts/dashboard/__init__.py
```

### Step 2: Extract config.py

Move all constants, path definitions, and pure utility functions. Run tests, verify imports.

### Step 3: Extract queries.py

Move all read-only functions. Update imports to use config. Run dashboard, verify all API endpoints return same data.

### Step 4: Extract views.py

Move all `_render_*` functions and the HTML template string. This is the largest move (~2,500 LOC). Views import from queries and config.

### Step 5: Extract actions.py

Move all write functions. Import from config and queries.

### Step 6: Refactor server.py

What remains in the file after steps 2-5 is the Handler class and main(). Update all references to use imports from the new modules.

### Step 7: Create shim

Replace `task_dashboard_server.py` with the thin shim that imports from the package.

### Step 8: Test

- Restart dashboard (`sudo systemctl restart task-dashboard`)
- Verify: main page loads, task detail pages load, API endpoints respond
- Verify: status changes work, respawn works
- Verify: session viewer resolves correctly
- Verify: memory search works
- Verify: incident stats load

Each step should be a separate commit so regressions are easy to bisect.

## What This Does NOT Change

- No new dependencies (stays on stdlib `http.server`)
- No URL changes (all routes identical)
- No behavior changes (pure mechanical refactor)
- No API contract changes
- No systemd unit changes (shim preserves the path)
- No auth model changes
- No deployment process changes (still `systemctl restart task-dashboard`)

## What This Enables (Future)

Once split, each module can evolve independently:

1. **queries.py** can get unit tests (pass in mock state dicts, assert query results)
2. **views.py** can be replaced with a template engine later (Jinja2) without touching data logic
3. **actions.py** can get write-side validation without cluttering the router
4. **server.py** routing can be simplified (e.g., route table instead of if/elif chain)
5. **New features** can be added by touching 1-2 files instead of navigating 5,600 lines

## Estimated Effort

This is a mechanical refactor — cut functions, paste into new files, update imports. No logic changes.

| Step | Effort |
|------|--------|
| Create package + config.py | 15 min |
| Extract queries.py | 30 min |
| Extract views.py | 30 min |
| Extract actions.py | 15 min |
| Refactor server.py + shim | 15 min |
| Test all routes | 15 min |
| **Total** | **~2 hours** |

## Risk

Low. This is a split, not a rewrite. If something breaks, the git diff shows exactly which function moved where. The shim ensures the systemd unit doesn't need updating.

The main risk is a missed import — a function in views.py that calls a helper that ended up in queries.py. The fix is always adding an import line, never a logic change.
