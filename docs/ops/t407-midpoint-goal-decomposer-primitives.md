# T407 — Midpoint goal-decomposer primitives for Hermes Taskmaster

## Scope
Extracted from `repos/futarchy-fi/midpoint-agi/src/midpoint/agents/models.py`, `agents/goal_decomposer.py`, `agents/goal_analyzer.py`, and `orchestrator.py`.

## 1) Data-model primitives worth reusing

1. **State snapshot object**
   - Midpoint `State`: `repository_path`, `description`, `git_hash`, `branch_name`, plus memory pointers.
   - Hermes mapping: task execution context should always carry repo path + objective description + evidence pointer (artifact path / hash).

2. **Goal object with explicit validation criteria**
   - Midpoint `Goal`: `description`, `validation_criteria`, `success_threshold`, metadata.
   - Hermes mapping: each Taskmaster task should keep explicit done criteria in `details`/docs reference and not rely on implicit “looks done”.

3. **Subgoal plan object**
   - Midpoint `SubgoalPlan`: `reasoning`, `next_state`, `validation_criteria`, `further_steps`, context metadata.
   - Hermes mapping: parent planner tasks should emit deterministic splitTaskIds + a concrete first executable child (already aligned with T360+ pattern).

4. **Task context bundle**
   - Midpoint `TaskContext` bundles state + goal + iteration + execution history.
   - Hermes mapping: worker should continue logging a compact run context in TASK_LOG (`action`, evidence, blocker, next) to preserve iteration history.

## 2) Planning-loop primitives worth reusing

1. **Analyze before decompose**
   - Midpoint `GoalAnalyzer` decides action category (`execute-*`, `decompose-*`, `validate`, `stop-*`) with explicit justification.
   - Hermes adaptation: preserve deterministic selector, but add a lightweight action classifier for complex pending tasks to decide direct-exec vs split before coding.

2. **Decomposition contract**
   - Midpoint decomposer enforces: propose multiple subtasks, pick first non-completed subtask, avoid duplicate of completed tasks.
   - Hermes adaptation: keep current anti-spin rule and add “first non-completed child” check when splitTaskIds exists.

3. **Iteration record**
   - Midpoint loop persists execution history/checkpoints.
   - Hermes adaptation: TASK_LOG already acts as durable iteration ledger; keep using start+result per run to avoid silent in-progress states.

## 3) Constraint/guardrail primitives worth reusing

1. **Structured output discipline**
   - Midpoint requires strict JSON outputs and retries once on parse failure.
   - Hermes adaptation: for planner-style tasks, enforce predictable artifact template (objective/current step/evidence/done criteria) to reduce ambiguity.

2. **Failure memory + stop actions**
   - Midpoint tracks failed attempts and allows explicit stop categories (`stop-impossible`, `stop-noprogress`, etc.).
   - Hermes adaptation: map to existing blocker+5WHY lifecycle and prefer early blocked transition after recurring signatures.

3. **Validation-first orientation**
   - Midpoint system prompt emphasizes test/validation criteria before implementation.
   - Hermes adaptation: for each coding/ops task, state verification command or evidence file before marking done.

## 4) Immediate Hermes integration notes (for T408)

- Add a small deterministic “action mode” helper for parent/scope-heavy tasks:
  - output: `execute_direct | split_required | block_external_dependency`.
- For split tasks, enforce “select first pending child whose deps are done” (already mostly true; codify as invariant in docs/worker policy).
- Expand TASK_LOG start evidence to include intended verification artifact path when available.

## Evidence
- `repos/futarchy-fi/midpoint-agi/src/midpoint/agents/models.py`
- `repos/futarchy-fi/midpoint-agi/src/midpoint/agents/goal_decomposer.py`
- `repos/futarchy-fi/midpoint-agi/src/midpoint/agents/goal_analyzer.py`
- `repos/futarchy-fi/midpoint-agi/src/midpoint/orchestrator.py`
