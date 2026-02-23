# T408 — Mapping midpoint primitives to Taskmaster child-task contract

## Objective
Translate midpoint goal-decomposer primitives into a deterministic Taskmaster contract for child-task planning/execution, covering split generation, acceptance gating, blocker transitions, and evidence logging.

## 1) Parent→child split contract (`splitTaskIds`)

### Trigger
Parent task enters split mode when complexity is multi-lane or dependencies can be isolated.

### Required parent fields
- `splitTaskIds: number[]` (non-empty)
- `splitGeneratedAtMs: epoch_ms`
- `status`: remains `in-progress` until all split children are terminal (`done`/`blocked`)

### Required child fields
Each child task must include:
- `id`
- `title` prefixed with parent reference (e.g., `T408.A ...` in title/details)
- `dependencies`: include parent prerequisites and any intra-split deps
- `status`: starts `pending`
- `priority`: inherited unless explicitly overridden

### Deterministic execution rule
When a parent has `splitTaskIds`, worker selection should execute the first runnable child (priority, then smallest id), not keep operating on the unsplit parent body.

## 2) Acceptance-gate contract

A task (parent or child) can transition to `done` only when all are true:
1. Defined verification evidence exists (command output, file artifact, or explicit state diff).
2. `details` (or referenced doc) records what was validated.
3. TASK_LOG contains at least one `start` and one completion line with evidence.

For parent tasks with `splitTaskIds`:
- Parent acceptance requires all children terminal and parent-level integration check documented.

## 3) Blocker transition contract

### Allowed transition to `blocked`
Set `status=blocked` when external dependency is unmet or recurring blocker policy triggers.

### Required blocker payload
- `blocker`: stable signature key (`snake_case`)
- `blockerDetails`: exact missing dependency/action required
- `blockedAtMs`
- TASK_LOG line including blocker signature and next dependency request

### Recurrence behavior
If same blocker repeats for 2 consecutive runs:
- Create/update incident in `5WHY.md`
- Keep one clear dependency request (no spam)
- Move on to next runnable task in same worker run when possible

## 4) Evidence logging contract (`TASK_LOG.md`)

Each active run writes:
1. `start` line immediately after pending→in-progress transition
2. terminal/progress line after meaningful step

Minimum fields per line:
- UTC timestamp
- task id
- action
- status
- evidence (file path, command, or observed state)
- blocker (if any)
- next step

Use `scripts/task_log_append.py` only (file-locking) to avoid malformed entries.

## 5) Midpoint primitive mapping table

- `Goal.validation_criteria` → Task acceptance gates + explicit verification evidence
- `SubgoalPlan.further_steps` → `splitTaskIds` + child dependency graph
- `TaskContext.execution_history` → TASK_LOG start/result ledger
- `stop-*` categories → deterministic `blocked` transition + 5WHY incident linkage

## 6) Worker invariants to enforce

1. Never mark parent `done` while any split child is non-terminal.
2. Never spawn fanout without explicit `splitTaskIds`.
3. Never run two agents for same split sub-task in one run.
4. Never claim completion without persisted status re-read from `tasks.json`.

## Expected downstream use (T409)
- Implement one minimal integration slice that enforces parent-with-splits selection and parent-done gating.
- Add verification script/check proving contract adherence on sample tasks.
