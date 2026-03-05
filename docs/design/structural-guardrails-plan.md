# Structural Guardrails Plan

Three harness engineering principles combined into one implementation plan:
- **#4: Fix the environment, not the agent** — make mistakes impossible, not just documented
- **#5: Dependency direction enforcement** — one-way imports between layers
- **#7: Plan-before-code enforcement** — require design docs before complex implementations

## Unifying Principle

Documentation tells agents what not to do. Structural guardrails make it impossible. The difference: a documented rule fails silently when an agent ignores it. A structural guardrail fails loudly and blocks the bad action.

---

## Part A: Fix the Environment, Not the Agent (#4)

### Problem

When agents make mistakes, we add instructions to AGENTS.md or CLAUDE.md. But agents don't always read those files, and instructions compete for context window space. Meanwhile, the broken tool/file/path that caused the mistake still sits there, waiting for the next agent to stumble on it.

### Current Traps

| Trap | What happens | Who falls in | Structural fix |
|------|-------------|-------------|----------------|
| `task_update.py` still callable | Writes to archived `tasks.json` (16,580 lines of stale data). Agent thinks it updated the task. Nothing happens in taskcore. | Any agent following old AGENTS.md instructions | Replace with error stub that points to MCP tools |
| `.taskmaster/tasks/tasks.json` still readable | 16K-line file with stale task data from pre-taskcore era. `tasks.py` reads it and shows outdated info. | Any agent using `tasks.py` | Replace file with a JSON stub: `{"error": "ARCHIVED — use taskcore API"}` |
| `tasks.py` reads from dead file | Reads `.taskmaster/tasks/tasks.json`, shows stale tasks. Agent thinks these are real. | Any agent checking task status | Rewrite to call taskcore HTTP API |
| `taskmaster_spawn_wrapper.py` importable | Dead script, creates entries in archived tasks.json | Automated references in recovery_audit_sink.py | Archive (GC agent T889 covers this) |
| `taskmaster_update_status.py` importable | Dead script, updates archived tasks.json | Same recovery references | Archive (GC agent T889 covers this) |
| `in_progress` accepted by scripts | Several scripts accept underscore status form without error. Agent uses it, taskcore rejects it later. | Agents typing status values | Validate at entry point, reject with error message |

### Fixes

#### Fix 1: `task_update.py` → Error Stub

Replace the entire 543-line script with a 15-line stub that fails immediately and tells the agent what to do instead:

```python
#!/usr/bin/env python3
"""ARCHIVED — task_update.py no longer works.

Use MCP tools instead:
  - submit_for_review  — mark task as ready for review
  - block_task         — mark task as blocked
  - complete_task      — mark task as done

Or use the taskcore HTTP API directly:
  POST http://127.0.0.1:18800/tasks/:id/events
"""
import sys
print("ERROR: task_update.py is archived. It wrote to .taskmaster/tasks/tasks.json which no longer exists.", file=sys.stderr)
print("Use MCP tools: submit_for_review, block_task, complete_task", file=sys.stderr)
print("Or: curl -X POST http://127.0.0.1:18800/tasks/<id>/events -d '{...}'", file=sys.stderr)
sys.exit(1)
```

The original file is preserved in `.archive/scripts/task_update.py` for reference. The unique logic (Telegram notifications, informed target delivery) has already been reimplemented in the taskcore dispatcher's `notifyInformed()`.

**Why not just delete it?** An agent that calls `python3 task_update.py` gets `FileNotFoundError` — an opaque error that doesn't tell it what to do instead. The stub gives an actionable error message. This is the harness engineering principle: errors should teach.

#### Fix 2: `.taskmaster/tasks/tasks.json` → Error Stub

Replace the 16,580-line stale file with:

```json
{
  "_error": "ARCHIVED — this file is no longer maintained",
  "_migration": "All task data is in taskcore. Use: curl http://127.0.0.1:18800/tasks",
  "_archived": "2026-03-02",
  "_backup": ".archive/.taskmaster/tasks.json.archived-20260302"
}
```

Any script that reads this file and tries to iterate tasks gets an empty task list (no `master.tasks` key, no list). Any script that checks for the `_error` key knows what happened. Any agent that `cat`s the file sees the migration message.

#### Fix 3: `tasks.py` → Rewrite to Use Taskcore API

Replace the `.taskmaster/tasks/tasks.json` reader with a taskcore HTTP client:

```python
TASKCORE_URL = "http://127.0.0.1:18800"

def _load_tasks() -> list:
    """Load tasks from taskcore HTTP API."""
    import urllib.request
    import urllib.error
    try:
        req = urllib.request.Request(f"{TASKCORE_URL}/tasks?limit=500")
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read())
            return data.get("tasks", [])
    except urllib.error.URLError as e:
        print(f"ERROR: Cannot reach taskcore at {TASKCORE_URL}: {e}", file=sys.stderr)
        sys.exit(1)
```

The status display and filtering logic stays the same — only the data source changes. Status field mapping: taskcore uses `phase` + `condition` instead of a single `status` string, so add a `_map_status()` function (same as the dashboard's `mapStatus()`).

#### Fix 4: Status Validation at Entry Points

Add validation to `scripts/delegate.py` and the MCP server (`scripts/openclaw-mcp-server.mjs`) that rejects underscore statuses with a clear error:

```python
VALID_STATUSES = {"pending", "in-progress", "review", "blocked", "done", "changes-requested"}
UNDERSCORE_MAP = {
    "in_progress": "in-progress",
    "changes_requested": "changes-requested",
}

def validate_status(status: str) -> str:
    if status in VALID_STATUSES:
        return status
    if status in UNDERSCORE_MAP:
        correct = UNDERSCORE_MAP[status]
        print(f"WARNING: '{status}' is deprecated. Auto-corrected to '{correct}'.", file=sys.stderr)
        return correct
    raise ValueError(f"Invalid status '{status}'. Valid: {', '.join(sorted(VALID_STATUSES))}")
```

**Design choice:** Auto-correct with a warning rather than hard-reject. This fixes the immediate mistake while teaching the agent the correct form. After the GC agent removes all underscore usage from the codebase, upgrade to hard-reject.

### What NOT to Fix Structurally

Some "mistakes" are better handled by documentation:
- **Wrong assignee** — agents sometimes assign to the wrong agent. This requires judgment, not validation.
- **Poor task descriptions** — too subjective for mechanical enforcement.
- **Missing context in blocked tasks** — hard to validate mechanically.

---

## Part B: Dependency Direction Enforcement (#5)

### Problem

The codebase has four layers that should have strict one-way dependencies:

```
apps/dashboard/  →  (HTTP only)  →  scripts/ dashboard server (port 3000)
                                      ↓
scripts/         →  (HTTP only)  →  core/ daemon (port 18800)
                                      ↓
core/middle/     →  (import)     →  core/core/
                                      ↓
core/core/       →  (nothing — pure state machine, zero external deps)
```

**Allowed:**
- `scripts/*.py` calling `core/` via HTTP API (`http://127.0.0.1:18800/...`)
- `core/middle/*.ts` importing from `core/core/*.ts`
- `apps/dashboard/` calling `scripts/` dashboard via HTTP (`/api/...`)
- Within-layer imports (`scripts/dashboard/` importing from `scripts/`)

**Forbidden:**
- `scripts/*.py` importing from `core/*.ts` directly (cross-language, wrong direction)
- `core/*.ts` importing from `scripts/*.py` (upward dependency)
- `apps/*.ts` importing from `scripts/*.py` (cross-language, wrong direction)
- `core/core/*.ts` importing from `core/middle/*.ts` (inner layer depending on outer)

### Current State

Good news — the codebase is **currently clean**:
- `scripts/*.py` importing from `core/` → **0 matches** (scripts use HTTP API correctly)
- `core/*.ts` importing from `scripts/` → **0 matches** (one false positive: a comment in `migrate-to-jsonl.ts`)
- `apps/` importing from `scripts/` → **0 matches**

The dependency direction is correct today. But nothing prevents a future agent from breaking it. A single `import { something } from "../../scripts/..."` in a core/ file would create a tight coupling that's hard to undo.

### Implementation: Policy Linter Rule

Add **Rule 8: `dependency_direction`** to the policy linter (T887):

```python
LAYER_RULES = [
    # (source_glob, forbidden_import_pattern, message)
    ("scripts/**/*.py", r"from\s+core[/.]|import\s+core[/.]",
     "scripts/ must not import from core/ directly. Use the taskcore HTTP API (port 18800)."),
    ("core/core/**/*.ts", r"from\s+['\"]\.*/middle/|from\s+['\"].*middle/",
     "core/core/ must not import from core/middle/. The core is a pure state machine with no external deps."),
    ("core/**/*.ts", r"from\s+['\"]\.*/scripts/|require\s*\(['\"].*scripts/",
     "core/ must not import from scripts/. Dependencies flow inward only."),
    ("apps/**/*.{ts,tsx}", r"from\s+['\"]\.*/scripts/|require\s*\(['\"].*scripts/",
     "apps/ must not import from scripts/. Use HTTP API calls."),
]
```

**Fix message:**
```
POLICY: Forbidden cross-layer import at {file}:{line}.
{message}
See: docs/policy/dependency-direction.md
```

**Excludes:** Test files, `.archive/`, docs.

### Supporting Doc: `docs/policy/dependency-direction.md`

A short (~30 line) policy doc explaining the layer model:

```markdown
# Dependency Direction Policy

## Layers (outer → inner)
1. apps/dashboard/ — React frontend
2. scripts/ — Python CLI tools and dashboard server
3. core/middle/ — TypeScript daemon, HTTP API, dispatcher
4. core/core/ — Pure state machine (zero external deps)

## Rule
Dependencies flow inward only. Each layer may only depend on the
layer directly inside it, and only via HTTP API (not direct imports).

## Why
Cross-layer imports create tight coupling. If scripts/ imports
core/core/types.ts, then renaming a type in core requires changing
scripts/ — a layer that should be independent. HTTP APIs provide
the necessary decoupling: each layer can change its internals
without breaking callers.
```

---

## Part C: Plan-Before-Code Enforcement (#7)

### Problem

Agents jump straight to coding without thinking through the design. This leads to:
- Wrong approach discovered midway, requiring expensive rework
- Missing edge cases not considered until review
- Scope creep because there's no written boundary
- Reviewers can't evaluate "did they solve the right problem?"

OpenAI's harness engineering: require a plan document before code starts. Not for every task — trivial changes don't need plans. But for anything above a complexity threshold, the plan is a prerequisite.

### Design: Metadata-Driven Gate

Add a `planRequired` field to task metadata. The dispatcher checks it before spawning:

```typescript
// In dispatcher.ts, before spawning an agent:
if (task.metadata.planRequired && !task.metadata.planDoc) {
    // Skip dispatch — task needs a plan first
    log(`Task ${task.id}: planRequired=true but no planDoc. Skipping dispatch.`);
    return;  // Don't dispatch — the task stays in ready/waiting
}
```

**How it works:**

1. **Task creation:** When creating a task, the creator sets `planRequired: true` for complex work:
   ```
   delegate({
     title: "Rewrite dashboard server",
     task: "...",
     metadata: { planRequired: true }
   })
   ```

2. **Plan phase:** An analyst agent (or the assignee) writes a plan doc in `docs/design/` and patches the task metadata:
   ```
   PATCH /tasks/:id/metadata
   { "planDoc": "docs/design/dashboard-rewrite-plan.md" }
   ```

3. **Dispatch gate:** The dispatcher sees `planDoc` is now set and proceeds with dispatch.

4. **Agent prompt:** The `buildPrompt()` function includes the plan doc contents in the agent's prompt:
   ```typescript
   if (task.metadata.planDoc) {
     const planPath = path.join(config.workspaceDir, task.metadata.planDoc as string);
     if (fs.existsSync(planPath)) {
       sections.push("## Implementation Plan");
       sections.push("");
       sections.push(fs.readFileSync(planPath, "utf-8"));
       sections.push("");
     }
   }
   ```

### Complexity Threshold

Not every task needs a plan. The threshold is priority-based:

| Priority | Plan required? | Rationale |
|----------|---------------|-----------|
| `critical` | Yes (auto-set) | High stakes, wrong approach is expensive |
| `high` | Yes (auto-set) | Significant work, worth planning |
| `medium` | Optional (creator decides) | Most tasks — plan if non-trivial |
| `low` | No | Quick fixes, simple changes |
| `backlog` | No | Not being worked yet |

**Auto-set logic** in the HTTP API's task creation handler:

```typescript
// In POST /tasks handler:
if (["critical", "high"].includes(priority) && !body.metadata?.planRequired === false) {
    metadata.planRequired = true;
}
```

Creators can explicitly set `planRequired: false` to override for high-priority but simple tasks.

### What Counts as a Plan

A valid plan doc (`docs/design/*.md`) must exist at the path in `planDoc`. The dispatcher checks `fs.existsSync()` — it doesn't validate the content. The content quality is the reviewer's job.

Recommended plan structure (not enforced, just convention):

```markdown
# {Feature} Plan
## Problem
## Design
## Implementation Steps
## Success Criteria
## Risk
```

### Prompt Integration

When the plan doc exists, `buildPrompt()` in `core/middle/prompt.ts` injects it after the task description:

```typescript
// After task description section:
const planDoc = task.metadata["planDoc"] as string | undefined;
if (planDoc) {
    const planPath = path.join(config.workspaceDir, planDoc);
    try {
        const planContent = fs.readFileSync(planPath, "utf-8");
        sections.push("## Implementation Plan");
        sections.push("");
        sections.push("Follow this plan. Do not deviate from the approach described here without documenting why.");
        sections.push("");
        sections.push(planContent);
        sections.push("");
    } catch {
        sections.push("## Implementation Plan");
        sections.push("");
        sections.push(`WARNING: Plan doc '${planDoc}' not found. Write the plan before starting implementation.`);
        sections.push("");
    }
}
```

This gives the executing agent the full plan in its context, so it knows what approach was approved.

---

## Implementation Steps

### Phase 1: Fix the Environment (Part A) — No dependencies

1. Archive `task_update.py` to `.archive/scripts/task_update.py`
2. Create error stub at `scripts/task_update.py` (15 LOC)
3. Replace `.taskmaster/tasks/tasks.json` with error stub JSON (5 lines)
4. Rewrite `scripts/tasks.py` to use taskcore HTTP API (~80 LOC change)
5. Add status validation to `scripts/delegate.py` entry point (~15 LOC)
6. Update AGENTS.md references from `task_update.py` to MCP tools (covered by T888)

### Phase 2: Dependency Direction Rule (Part B) — Depends on T887

7. Add Rule 8 (`dependency_direction`) to `scripts/lint/policy_lint.py` (~30 LOC)
8. Create `docs/policy/dependency-direction.md` (~30 LOC)
9. Run `--all` to verify 0 current violations (expected: clean)

### Phase 3: Plan-Before-Code Gate (Part C) — Depends on nothing

10. Add `planRequired` and `planDoc` to task metadata conventions in `docs/ops/agent-task-lifecycle.md`
11. Add auto-set logic for critical/high priority in `core/middle/http.ts` POST /tasks handler (~10 LOC)
12. Add dispatch gate in `core/middle/dispatcher.ts` (~10 LOC)
13. Add plan doc injection in `core/middle/prompt.ts` buildWorkPrompt (~15 LOC)
14. Test: create a high-priority task without planDoc → verify it stays undispatched
15. Test: patch planDoc metadata → verify dispatch proceeds
16. Test: verify plan content appears in agent prompt

## Success Criteria

### Part A
- `python3 scripts/task_update.py --task-id 1 --status review` → exits 1 with clear error pointing to MCP tools
- `python3 scripts/tasks.py` → shows live taskcore data, not stale .taskmaster data
- `cat .taskmaster/tasks/tasks.json` → shows ARCHIVED error stub
- `scripts/delegate.py --status in_progress` → auto-corrects to `in-progress` with warning

### Part B
- Policy linter Rule 8 exists and catches cross-layer imports
- `python3 scripts/lint/policy_lint.py --all` shows 0 dependency direction violations
- Adding `from core.core.types import Task` to a script → lint blocks commit

### Part C
- High-priority task without planDoc stays in ready (not dispatched)
- Setting planDoc metadata triggers dispatch
- Agent prompt includes full plan doc content
- Medium-priority task without planRequired dispatches normally (no gate)

## Risk

**Part A: Very low.** Error stubs are additive. Original files preserved in `.archive/`. Any script that was already broken (writing to stale tasks.json) now fails loudly instead of silently — this is strictly better.

**Part B: Very low.** Currently 0 violations. The rule only prevents regression.

**Part C: Low.** The gate only applies to tasks with `planRequired: true`. All existing tasks and low/medium tasks are unaffected. Auto-set only applies to new critical/high tasks. Override with `planRequired: false` if needed.

**Rollback:**
- Part A: `git checkout .taskmaster/tasks/tasks.json && git mv .archive/scripts/task_update.py scripts/`
- Part B: Remove Rule 8 from policy linter
- Part C: Remove the 3 code additions (dispatcher gate, http auto-set, prompt injection). All are <15 LOC each.

## Estimated Effort

| Phase | Changes | LOC | Effort |
|-------|---------|-----|--------|
| Phase 1 (Fix environment) | 5 files | ~120 | 45 min |
| Phase 2 (Dependency rule) | 2 files | ~60 | 15 min |
| Phase 3 (Plan gate) | 3 files + doc | ~80 | 30 min |
| **Total** | **10 files** | **~260** | **~1.5 hours** |
