# Task: Persist Task Transitions with Rich Dispatch Data

## Problem

Task state transitions (pending → in-progress → review → done/blocked) are partially tracked:
- `tasks.json` has `metadata.lastDispatchedAt` but no transition history
- `events.jsonl` logs dashboard-initiated changes but not executor-initiated ones
- No record of: which agent was dispatched, which model was used, how long the run took, exit code, stderr summary, retry count at time of dispatch

This makes it impossible to answer questions like:
- "How many times was T512 retried before it succeeded?"
- "What was the average runtime for coder vs analyst tasks?"
- "Which tasks were auto-reverted vs agent-transitioned?"

## Proposed Solution

### 1. Transition event emitter in task-executor.mjs

Add `emitTransition()` that writes to `data/task-dashboard/transitions.jsonl`:

```json
{
  "ts": "2026-02-24T14:30:52.847Z",
  "task_id": 512,
  "from_status": "pending",
  "to_status": "in-progress",
  "trigger": "executor-dispatch",
  "agent": "coder",
  "run_phase": "work",
  "retry_count": 0,
  "dispatch": {
    "model": "claude-sonnet-4-6",
    "prompt_tokens": 4200,
    "started_at": "2026-02-24T14:30:52.847Z"
  },
  "outcome": null
}
```

On child exit, emit a second event with outcome:

```json
{
  "ts": "2026-02-24T14:35:12.123Z",
  "task_id": 512,
  "from_status": "in-progress",
  "to_status": "review",
  "trigger": "agent-self-transition",
  "agent": "coder",
  "run_phase": "work",
  "retry_count": 0,
  "outcome": {
    "exit_code": 0,
    "signal": null,
    "runtime_sec": 259,
    "stderr_summary": null,
    "incident_id": null
  }
}
```

### 2. Fields to capture

| Field | Source | Purpose |
|-------|--------|---------|
| `task_id` | tasks.json | Which task |
| `from_status` / `to_status` | Before/after | State transition |
| `trigger` | executor logic | `executor-dispatch`, `agent-self-transition`, `executor-revert`, `executor-block`, `dashboard-manual` |
| `agent` | task.assignee | Which agent ran |
| `run_phase` | dispatch logic | `work` or `review` |
| `retry_count` | task.metadata | Retry number at time of event |
| `dispatch.model` | agent config | Which LLM model |
| `dispatch.started_at` | run.startedAt | When dispatch began |
| `outcome.exit_code` | proc.exit | Process exit code |
| `outcome.runtime_sec` | calculated | Wall-clock duration |
| `outcome.stderr_summary` | stderr tail | Last 200 chars of stderr |
| `outcome.incident_id` | incident system | Linked incident if failure |

### 3. Integration with dashboard

- Add `/api/transitions?task_id=512` endpoint
- Show transition timeline in task detail view
- Aggregate for stats: avg runtime, retry rate, agent success rate

### 4. Integration with incidents

When a transition results in an incident (crash, timeout, retry-exhausted), the transition record links to the incident via `outcome.incident_id`. This creates a bidirectional link between the operational event (transition) and the incident record.

## Acceptance criteria

- [ ] Every status change in task-executor.mjs emits a transition record
- [ ] Dashboard status changes also emit transition records
- [ ] Transition records include dispatch metadata (agent, model, phase)
- [ ] Outcome records include runtime, exit code, incident linkage
- [ ] `/api/transitions` endpoint queries the data
- [ ] Task detail view shows transition timeline
