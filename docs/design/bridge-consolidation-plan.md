# Bridge Consolidation Plan

## Current State: Six Files Doing Three Things

Three operations (delegate, update status, MCP tool interface) are each implemented twice — once in `scripts/` (live, used by agents) and once in `core/middle/` (unused bridge files):

### Operation 1: Create Task (Delegate)

| File | Language | LOC | Status | Backend |
|------|----------|-----|--------|---------|
| `scripts/delegate.py` | Python | 260 | **LIVE** | Taskcore HTTP API (`POST /tasks`) |
| `core/middle/delegate-bridge.py` | Python | 117 | **UNUSED** | Taskcore HTTP API (`POST /tasks`) |

Both call the same endpoint. `delegate.py` has significantly more features: registry-driven validation, `--informed` normalization (session key inference, env var defaults, dedup), `--depends-on` support, error handling with `SystemExit`. The bridge is a stripped-down version with hardcoded agent lists.

**Live callers of `delegate.py`:**
- Agents via CLI: `python3 scripts/delegate.py --title ... --task ...`
- Referenced in `AGENTS.md` and `team/DELEGATION.md`
- The MCP server (`openclaw-mcp-server.mjs`) reimplements the same logic in JavaScript rather than calling `delegate.py`

**Live callers of `delegate-bridge.py`:** None.

### Operation 2: Update Task Status

| File | Language | LOC | Status | Backend |
|------|----------|-----|--------|---------|
| `scripts/task_update.py` | Python | 543 | **LIVE** | Direct file I/O (`.taskmaster/tasks/tasks.json`) |
| `core/middle/task-update-bridge.py` | Python | 106 | **UNUSED** | Taskcore HTTP API (`POST /tasks/:id/status`) |

**Critical finding:** These use DIFFERENT backends.

`task_update.py` reads/writes directly to `.taskmaster/tasks/tasks.json` — the **old task system**. This file was archived on 2026-03-02 when all write paths were migrated to taskcore. If agents still call `task_update.py`, it either fails (file not found) or writes to a stale shadow copy that nothing reads.

`task-update-bridge.py` correctly routes through the taskcore HTTP API, but nobody calls it.

`task_update.py` also has substantial extra logic the bridge lacks:
- Review checklist validation (structured `review-checklist` JSON blocks)
- Comment appending with round numbering
- Informed target notification (Telegram via `openclaw message send`)
- Task log appending (via `task_log_append.py` subprocess)
- Status emoji mapping for Telegram notifications

**Live callers of `task_update.py`:**
- Agents via CLI: `python3 scripts/task_update.py --task-id 502 --status review ...`
- Referenced in `AGENTS.md` (lines 63, 73)
- The MCP server (`openclaw-mcp-server.mjs`) does NOT call `task_update.py` — it calls taskcore HTTP API directly

**Live callers of `task-update-bridge.py`:** None.

### Operation 3: MCP Tool Interface

| File | Language | LOC | Status | Tools |
|------|----------|-----|--------|-------|
| `scripts/openclaw-mcp-server.mjs` | JavaScript | 817 | **LIVE** | 10 tools |
| `core/middle/mcp-bridge.ts` | TypeScript | 383 | **UNUSED** | 4 tools |

Both implement MCP stdio (JSON-RPC 2.0). The MCP server has 10 tools:
`delegate`, `list_available_tasks`, `claim_task`, `complete_task`, `submit_for_review`, `block_task`, `release_task`, `extend_lease`, `report_cost`, `report_incident`

The bridge has 4 tools:
`delegate`, `update_status`, `update_metadata`, `report_incident`

Both route to the taskcore HTTP API. The MCP server additionally imports `appendIncident` from `incident.mjs` for the `report_incident` tool.

**Live callers of `openclaw-mcp-server.mjs`:**
- `.mcp.json` in workspace root — this is the MCP server that Claude Code loads

**Live callers of `mcp-bridge.ts`:** None.

### Duplicated Logic Across Files

Beyond the three pairs, there's also duplicated helper code:

| Logic | Implemented In |
|-------|---------------|
| Informed target normalization | `delegate.py`, `task_update.py`, `openclaw-mcp-server.mjs` (3x) |
| Session key → Telegram target parsing | `delegate.py`, `task_update.py`, `openclaw-mcp-server.mjs` (3x) |
| Registry loading (agent/reviewer/consulted choices) | `delegate.py`, `openclaw-mcp-server.mjs` (2x) |
| Taskcore HTTP POST helper | `delegate.py`, `delegate-bridge.py`, `task-update-bridge.py`, `openclaw-mcp-server.mjs` (4x) |

## What Can Go Wrong

1. **Stale `task_update.py`**: Agents calling `task_update.py` write to the old `tasks.json` file. Taskcore doesn't see these updates. Status changes are silently lost. This is likely already happening.

2. **Informed logic drift**: The three implementations of `normalizeInformed` are ~60 LOC each. If a bug is fixed in one, the others stay broken.

3. **Registry drift**: `delegate-bridge.py` has hardcoded agent lists (`["coder", "analyst", "coder-lite", "hermes", "ceo", "orchestrator"]`) while `delegate.py` and the MCP server read from `agents/registry.json`. Adding an agent to the registry doesn't update the bridge.

4. **Incident emitter drift**: `mcp-bridge.ts` has a 5th independent incident emitter (lines 234-267) with a non-standard ID format (`INC-{timestamp}-{random}` instead of `inc_YYYYMMDD_HHMMSS_xxxxx`), no dedup, and no Telegram notification. This is separate from the 4 emitters covered in the incident consolidation plan.

## Solution: Archive Bridges, Fix task_update.py

### Part 1: Archive the three unused bridge files

The bridge files in `core/middle/` are unused — no callers reference them. They were created as reference implementations when taskcore was being developed, before `scripts/delegate.py` was migrated to use the taskcore API.

```bash
# In the core/ repo (nested git repo)
mkdir -p .archive/middle-bridges
git mv middle/delegate-bridge.py .archive/middle-bridges/
git mv middle/task-update-bridge.py .archive/middle-bridges/
git mv middle/mcp-bridge.ts .archive/middle-bridges/
```

These files are preserved in git history and in the archive directory. They can be restored if needed.

### Part 2: Migrate task_update.py from file I/O to taskcore API

This is the critical fix. `task_update.py` currently:
1. Reads `.taskmaster/tasks/tasks.json`
2. Finds the task by ID
3. Modifies it in-place (status, evidence, metadata)
4. Writes the file back
5. Sends Telegram notifications

After migration, it should:
1. POST to `http://127.0.0.1:18800/tasks/{id}/status` with `{status, evidence, blocker}`
2. Send Telegram notifications (keep this — taskcore's `notifyInformed` handles some but not all notification paths)

**What to keep from the current `task_update.py`:**
- CLI interface (all `--task-id`, `--status`, `--evidence`, `--blocker`, `--comment`, `--next` args) — agents depend on this
- Status normalization (`in_progress` → `in-progress`, etc.)
- Telegram notification to status group (`_notify_telegram`)
- Informed target notification (`_notify_informed_targets`)
- Task log appending (`_log_to_task_log`)

**What to replace:**
- `_load_tasks()` / `_save_tasks()` — replace with HTTP call to taskcore
- Direct file manipulation of `tasks.json`
- Review checklist validation — move to taskcore or keep in the CLI as pre-flight check

**What to remove:**
- `TASKS_JSON` path constant (no longer reading files)
- `_append_task_comment` (taskcore handles comments via events)
- Direct metadata manipulation

```python
# New core logic:
def _taskcore_post(path: str, body: dict) -> dict:
    """POST JSON to taskcore HTTP API."""
    url = f"http://127.0.0.1:{TASKCORE_PORT}{path}"
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode("utf-8"))

def main():
    # ... parse args, normalize status ...

    # Build request
    body = {"status": canonical}
    if args.evidence:
        body["evidence"] = args.evidence
    if args.blocker and args.blocker != "none":
        body["blocker"] = args.blocker

    # Optional: pre-flight review checklist validation
    if canonical in {"done", "pending", "changes-requested"} and args.evidence:
        checklist = _extract_review_checklist(args.evidence)
        if checklist:
            ok, msg = _valid_review_checklist(checklist, ...)
            if not ok:
                print(json.dumps({"error": f"Invalid review-checklist: {msg}"}))
                return 1

    # Call taskcore
    result = _taskcore_post(f"/tasks/{args.task_id}/status", body)

    # Notify (keep existing notification logic)
    old_status = result.get("previousPhase", "?")
    title = result.get("title", "")
    _notify_telegram(args.task_id, title, old_status, canonical, args.evidence)
    # ... informed targets ...
```

### Part 3: Extract shared informed normalization

The informed target normalization logic is duplicated 3 times (~60 LOC each). Extract it:

**Option A (recommended):** Keep it in `delegate.py` and `task_update.py` separately but as a shared import:

Create `scripts/informed.py` (~80 LOC):

```python
"""Shared informed-target normalization for delegate.py and task_update.py."""

EXPLICIT_EMPTY_MARKERS = {"none", "off", "false", "0", "-", "null"}
SESSION_MARKERS = {"session", "current-session", "telegram:session"}

def parse_telegram_from_session_key(session_key: str | None) -> str | None:
    """Extract telegram:chatId from an OpenClaw session key."""
    # ... existing logic ...

def normalize_informed(values: list[str] | None, *, allow_env_default: bool = True) -> list[str]:
    """Normalize informed target values."""
    # ... existing logic ...

def parse_telegram_target(token: str) -> tuple[str | None, str] | None:
    """Parse a telegram informed target into (account, chatId)."""
    # ... existing logic from task_update.py ...
```

Then both `delegate.py` and `task_update.py` import from it:

```python
from informed import normalize_informed, parse_telegram_target
```

**Option B:** Have `openclaw-mcp-server.mjs` call `delegate.py` via subprocess instead of reimplementing. This eliminates the JavaScript duplication entirely (covered in the incident emitter consolidation plan's MCP server migration).

### Part 4: Deduplicate MCP tools in openclaw-mcp-server.mjs

The MCP server reimplements `delegate` and `update_status` logic inline. Two options:

**Option A (minimal, recommended):** Leave the MCP server as-is. It calls the taskcore API directly, which is correct. The duplication with `delegate.py` is at the "build HTTP request body" level — trivial and unlikely to drift.

**Option B (thorough):** Have the MCP server's `delegate` handler call `python3 scripts/delegate.py` via subprocess. This eliminates the informed normalization duplication but adds ~50ms latency per delegate call. Similar trade-off to the incident emitter consolidation.

**Recommendation:** Option A. The MCP server's delegate handler is 30 LOC. The informed normalization in the MCP server handles the exact same env vars. The risk of drift is low, and the benefit of keeping it in-process (no subprocess overhead, no Python startup) outweighs the duplication cost.

## Implementation Steps

### Step 1: Archive bridge files in core/ repo

```bash
cd /home/ubuntu/.openclaw/workspace/core
mkdir -p .archive/middle-bridges
git mv middle/delegate-bridge.py .archive/middle-bridges/
git mv middle/task-update-bridge.py .archive/middle-bridges/
git mv middle/mcp-bridge.ts .archive/middle-bridges/
git commit -m "Archive unused bridge files — superseded by scripts/{delegate,task_update}.py and openclaw-mcp-server.mjs"
```

Update `core/README.md` to remove references to the bridge files.

### Step 2: Create scripts/informed.py

Extract the shared informed normalization logic from `delegate.py` and `task_update.py`. Keep the Python implementations in sync by importing from one place.

### Step 3: Migrate task_update.py to taskcore API

This is the most important step. Replace the file I/O backend with HTTP calls to taskcore:

1. Remove `TASKS_JSON`, `_load_tasks()`, `_save_tasks()`, `_append_task_comment()`
2. Add `_taskcore_post()` helper (same pattern as `delegate.py`)
3. Call `POST /tasks/{id}/status` instead of modifying the JSON file
4. Keep review checklist validation as a pre-flight check
5. Keep Telegram notifications
6. Keep task log appending
7. Import informed normalization from `scripts/informed.py`

### Step 4: Update delegate.py imports

Replace inline informed normalization with import from `scripts/informed.py`.

### Step 5: Verify all callers

| Caller | How to verify |
|--------|--------------|
| `delegate.py` CLI | `python3 scripts/delegate.py --title "test" --task "test" --reviewer kelvin` |
| `task_update.py` CLI | `python3 scripts/task_update.py --task-id 757 --status review --evidence "test"` |
| MCP `delegate` tool | Create a task via Claude Code MCP |
| MCP `complete_task` tool | Mark a task done via MCP |
| MCP `block_task` tool | Block a task via MCP |

### Step 6: Remove dead code references

- Remove bridge file references from `core/README.md`
- Update `docs/design/scripts-directory-reorganization-plan.md` if it mentions bridges

## What This Does NOT Change

- MCP server (`openclaw-mcp-server.mjs`) — stays as-is, its taskcore API calls are correct
- `.mcp.json` configuration — unchanged
- Taskcore HTTP API — unchanged
- Taskcore daemon behavior — unchanged
- `delegate.py` CLI interface — identical
- `task_update.py` CLI interface — identical (args, exit codes, output format)
- Agent workflows — agents call the same scripts with the same arguments

## Risk Assessment

### Step 1 (archive bridges): Zero risk
The bridge files are unused. Archiving them has no effect.

### Step 2 (shared informed.py): Low risk
Pure refactor — extract to shared module, update imports. Both scripts keep their exact behavior.

### Step 3 (task_update.py migration): Medium risk
This is the only behavioral change. The script switches from file I/O to HTTP calls. Risks:
- If taskcore daemon is down, `task_update.py` fails (before, it could write to the file even if taskcore was down)
- The taskcore API may return different data than what was previously read from `tasks.json`
- Review checklist validation runs before the HTTP call — if taskcore already validates checklists, this could double-validate

**Mitigation:** The taskcore daemon is already the source of truth. If it's down, task updates shouldn't succeed anyway (they'd be invisible to the system). The migration makes `task_update.py` consistent with how `delegate.py` and the MCP server already work.

### Steps 4-6: Zero to low risk
Import changes and documentation updates only.

## Estimated Effort

| Step | Effort |
|------|--------|
| Archive 3 bridge files | 5 min |
| Create `scripts/informed.py` | 20 min |
| Migrate `task_update.py` to taskcore API | 30 min |
| Update `delegate.py` imports | 10 min |
| Verify all callers | 15 min |
| Clean up references | 5 min |
| **Total** | **~1.5 hours** |

## Appendix: Full Caller Map Before and After

### Before (6 files, 3 unused)

```
                  ┌─────────────────────────────────┐
                  │     scripts/delegate.py (260)     │  ← LIVE
                  │   Full features, taskcore API     │
                  └──┬──────────────┬────────────────┘
                     │ CLI          │ import
                     ▼              ▼
                  agents        team/DELEGATION.md


  core/middle/delegate-bridge.py (117)  ← UNUSED, archive
  core/middle/task-update-bridge.py (106) ← UNUSED, archive
  core/middle/mcp-bridge.ts (383)       ← UNUSED, archive


                  ┌─────────────────────────────────┐
                  │   scripts/task_update.py (543)    │  ← LIVE but BROKEN
                  │   Writes to OLD tasks.json!       │
                  │   Telegram + review checklist     │
                  └──┬──────────────┬────────────────┘
                     │ CLI          │ subprocess
                     ▼              ▼
                  agents        task_log_append.py


                  ┌─────────────────────────────────┐
                  │ scripts/openclaw-mcp-server.mjs   │  ← LIVE
                  │ 10 MCP tools, taskcore API        │
                  │ Duplicates informed normalization │
                  └──────────────────────────────────┘
                     │ .mcp.json
                     ▼
                  Claude Code agents
```

### After (3 files, all working)

```
                  ┌──────────────────────────────────┐
                  │     scripts/informed.py (80)       │  ← NEW shared module
                  └──┬──────────────────────────┬────┘
                     │ import                   │ import
                     ▼                          ▼
  ┌──────────────────────────┐   ┌──────────────────────────────┐
  │  scripts/delegate.py      │   │  scripts/task_update.py       │
  │  Full features            │   │  FIXED: taskcore API          │
  │  Taskcore API             │   │  + review checklist           │
  │  Informed via informed.py │   │  + Telegram notifications     │
  └───────────────────────────┘   └───────────────────────────────┘


                  ┌──────────────────────────────────┐
                  │ scripts/openclaw-mcp-server.mjs    │
                  │ 10 MCP tools, taskcore API         │
                  │ Inline informed (acceptable dup)   │
                  └────────────────────────────────────┘


  .archive/middle-bridges/delegate-bridge.py     ← archived
  .archive/middle-bridges/task-update-bridge.py  ← archived
  .archive/middle-bridges/mcp-bridge.ts          ← archived
```

## Appendix: task_update.py Status Mapping

The current `task_update.py` normalizes statuses to hyphenated form. The taskcore API uses phase-based terminology. The mapping:

| CLI `--status` | task_update.py canonical | Taskcore API equivalent |
|----------------|------------------------|------------------------|
| `pending` | `pending` | `POST /tasks/:id/status` → `{status: "pending"}` |
| `in_progress` / `in-progress` | `in-progress` | `POST /tasks/:id/claim` (handled by MCP/dispatcher) |
| `changes_requested` / `changes-requested` | `changes-requested` | `POST /tasks/:id/status` → `{status: "pending"}` |
| `review` | `review` | `POST /tasks/:id/status` → `{status: "review"}` |
| `blocked` | `blocked` | `POST /tasks/:id/status` → `{status: "blocked", blocker: "..."}` |
| `done` | `done` | `POST /tasks/:id/status` → `{status: "done", evidence: "..."}` |

The taskcore HTTP API's `/tasks/:id/status` endpoint accepts: `pending`, `review`, `blocked`, `done`, `execute`. The `changes-requested` and `in-progress` statuses map to `pending` and `execute` respectively.
