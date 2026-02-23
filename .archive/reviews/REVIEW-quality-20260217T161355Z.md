# Review — Quality (20260217T161355Z)

## Scope
Parallelization reliability + orchestration correctness after T333/T335 updates.

## Recommendations
1. Add a unit test for `scripts/task_dashboard_app.js` assignment row rendering to prevent regression of empty `assignmentMeta`.
2. Add a schema check in `scripts/task_state_export.py` that fails export when `agentAssignments` is malformed (missing taskId/agentId).
3. Add a guard test in `scripts/agent_map_update.py` for duplicate assignment replacement semantics to ensure deterministic dedupe order.
4. Add integration assertion that Task worker prompt block includes `--sub-task-id` whenever split-only fanout policy is present.
