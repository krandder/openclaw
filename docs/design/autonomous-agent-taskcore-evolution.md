# Taskcore Evolution: Autonomous Agent Architecture

## Context

Taskcore is migrating from a **dispatcher-driven** model (taskcore spawns agents as one-shot processes) to an **agent-autonomous** model (OpenClaw agents are persistent, self-directing actors that pull work from taskcore). This is a **full cutover** — the dispatcher will be disabled, not run alongside autonomous agents.

This document is the design brief for evolving the taskcore state machine, retry dynamics, lease mechanics, and cost tracking to support this new model.

## Current Architecture (Dispatcher Model)

### How it works today

```
Taskcore dispatcher loop (every 10s)
  -> finds dispatchable tasks (condition=ready, not terminal, attempts not exhausted)
  -> spawns: openclaw agent --agent <id> --session-id <uuid> -m "/new <prompt>"
  -> agent runs as one-shot process (1-15 min)
  -> agent exits
  -> dispatcher parses exit code + stdout, submits events
```

### Current state machine lifecycle per attempt

```
ready
  -> LeaseGranted (attempts[phase].used += 1, condition=leased, leaseExpiresAt set)
    -> AgentStarted (condition=active, leaseExpiresAt CLEARED)
      -> SUCCESS: agent calls POST /tasks/:id/status {status:"done"} -> terminal
      -> FAILURE: process exits non-zero -> dispatcher submits RetryScheduled
        -> condition=retryWait, retryAfter=now+backoff
          -> tick: BackoffExpired -> condition=ready -> dispatcher picks it up again
      -> TIMEOUT: dispatcher kills process after agentTimeoutMs -> RetryScheduled
      -> LEASE_TIMEOUT: if AgentStarted never fires, tick fires LeaseExpired -> retryWait
```

### Key state fields on Task

```typescript
interface Task {
  phase: "analysis" | "decomposition" | "execution" | "review" | null;
  condition: "ready" | "leased" | "active" | "waiting" | "retryWait" | "exhausted" | null;
  terminal: "done" | "failed" | "blocked" | "canceled" | null;

  currentFenceToken: number;        // monotonically increasing, guards stale events
  leasedTo: string | null;          // agent ID holding the lease
  leaseExpiresAt: number | null;    // timestamp, clock fires LeaseExpired when passed
  currentSessionId: string | null;  // session UUID for dashboard tracking
  retryAfter: number | null;        // timestamp, clock fires BackoffExpired when passed
  lastAgentExitAt: number | null;   // used for agent_exit_followup_timeout (60s)

  attempts: {
    analysis:      { used: number; max: number };  // default max: 4
    decomposition: { used: number; max: number };  // default max: 3
    execution:     { used: number; max: number };  // default max: 8
    review:        { used: number; max: number };  // default max: 6
  };

  cost: { allocated: number; consumed: number };
  contextBudget: number;

  failureSummaries: FailureSummary[];
  reviewState: ReviewState | null;
}
```

### Attempt counting (current)

- `LeaseGranted` increments `attempts[phase].used` by 1 (reducer.ts:268)
- The clock checks `attempts[phase].used >= attempts[phase].max` and fires `TaskExhausted` if exceeded (clock.ts:92-105)
- Default budgets: analysis=4, decomposition=3, execution=8, review=6
- Once exhausted, the task pauses (condition=exhausted). Can be revived via POST /tasks/:id/budget

### Retry reasons (RetryScheduled.reason union)

```typescript
"agent_crashed" | "agent_timeout" | "lease_expired" | "no_progress" | "agent_exit_followup_timeout" | "orphaned_on_restart"
```

### Clock-driven automatic events (clock.ts)

The CoreClock.collectDueEvents() runs every ~1s and fires:
- `BackoffExpired` when `condition=retryWait` and `retryAfter <= now`
- `LeaseExpired` when `condition=leased` and `leaseExpiresAt <= now`
- `TaskExhausted` when attempts exhausted or cost exhausted
- `RetryScheduled` for agent_exit_followup_timeout (active task where agent exited >60s ago but no status update came)
- `DependencySatisfied` when dependency target reaches terminal
- `CheckpointTriggered` for review checkpoints

### Validation constraints (validator.ts)

- `LeaseGranted` requires: condition=ready, phase matches, fenceToken strictly increasing, attempt budget not exhausted
- `RetryScheduled` requires: condition=active or leased, fenceToken matches, phase matches
- `BackoffExpired` requires: condition=retryWait

## New Architecture (Autonomous Agent Model)

### How it will work

```
OpenClaw agent (persistent, session-continuous)
  -> triggered by: heartbeat (every 15-30m), cron, system event, or Telegram
  -> calls MCP tool: list_available_tasks(agent_id="coder")
  -> picks highest-priority task
  -> calls MCP tool: claim_task(task_id="123", agent_id="coder")
     -> taskcore: LeaseGranted + AgentStarted (atomic, NO attempt burned)
     -> lease timeout set (default 1 hour)
  -> agent works on the task (may take multiple conversation turns)
     -> periodically: extend_lease() to prevent timeout
     -> periodically: report_cost() to track spend
     -> may retry internally (different approach, re-read context, etc.)
  -> agent finishes:
     -> complete_task() / submit_for_review() — success path
     -> release_task(workPerformed=false) — soft release, no attempt burned
     -> release_task(workPerformed=true) — hard release, attempt burned
     -> block_task() — terminal block
  -> agent checks for more work, or goes idle until next trigger
```

### New state machine lifecycle

```
CLAIM:
  ready
    -> LeaseGranted (condition=leased, fenceToken++, NO attempt increment)
      -> AgentStarted (condition=active, leaseExpiresAt PRESERVED from LeaseGranted)

ACTIVE WORK:
  active: agent works, extends lease, reports cost

SUCCESS PATHS:
  active -> complete_task -> PhaseTransition / TaskCompleted -> next phase or terminal
  active -> submit_for_review -> PhaseTransition -> review.ready
  active -> block_task -> TaskBlocked -> blocked (terminal)

RELEASE PATHS:
  active -> release_task(workPerformed=false) -> LeaseReleased -> ready
            (no attempt burned, no backoff, immediately claimable)
  active -> release_task(workPerformed=true) -> LeaseReleased -> ready
            (attempt burned, no backoff, another agent can claim immediately)

TIMEOUT PATH:
  active -> clock: leaseExpiresAt passed -> LeaseExpired -> retryWait
            (attempt burned, backoff applied — genuine stall)
  retryWait -> clock: retryAfter passed -> BackoffExpired -> ready

EXHAUSTION:
  ready -> clock: attempts[phase].used >= max -> TaskExhausted -> exhausted
```

### Key differences from dispatcher model

| Aspect | Dispatcher model | Autonomous model |
|--------|-----------------|------------------|
| Attempt increment | On LeaseGranted (pre-burned) | On failure only (LeaseExpired, LeaseReleased with workPerformed) |
| Lease timeout after AgentStarted | Cleared (null) | Preserved (default 1 hour, extendable) |
| Agent exit detection | AgentExited event from process exit | LeaseExpired from clock timeout |
| Cost tracking | AgentExited.reportedCost | CostReported events during active work |
| Retry within session | Not possible (one-shot process) | Agent retries internally, no state machine events |
| Release without penalty | Not possible (RetryScheduled burns attempt via LeaseGranted) | LeaseReleased with workPerformed=false |

### What's already built

1. **POST /tasks/:id/claim** endpoint (http.ts) — atomically submits LeaseGranted + AgentStarted + MetadataUpdated (records claimSessionId, claimSessionKey, claimedAt, claimedBy, claimSource)

2. **POST /tasks/:id/release** endpoint (http.ts) — currently submits RetryScheduled (will be changed to LeaseReleased)

3. **MCP tools** (openclaw-mcp-server.mjs v3.0):
   - `list_available_tasks` — query dispatchable tasks filtered by agent_id
   - `claim_task` — wraps POST /tasks/:id/claim
   - `complete_task` — wraps POST /tasks/:id/status {status:"done"}
   - `submit_for_review` — wraps POST /tasks/:id/status {status:"review"}
   - `block_task` — wraps POST /tasks/:id/status {status:"blocked"}
   - `release_task` — wraps POST /tasks/:id/release

## Problems and Solutions

### Problem 1: Attempt burning on claim/release cycles

**Current behavior**: Each `LeaseGranted` increments `attempts[phase].used` by 1. A claim-release-reclaim cycle burns 2 attempts even if the agent never did real work.

**Solution**: Remove the attempt increment from `LeaseGranted` entirely. Attempts are only burned on genuine failures:

- `LeaseExpired` (clock-driven timeout) — agent stalled, attempt burned
- `LeaseReleased` with `workPerformed=true` — agent genuinely tried and failed, attempt burned
- `LeaseReleased` with `workPerformed=false` — administrative release, no attempt burned

This eliminates increment/decrement symmetry. Attempts strictly count real failures.

### Problem 2: Stall detection for autonomous agents

**Current behavior**: `AgentStarted` clears `leaseExpiresAt`. Stall detection relies on `agent_exit_followup_timeout` (60s after `lastAgentExitAt`). Autonomous agents never exit, so neither mechanism works.

**Solution**: `AgentStarted` no longer clears `leaseExpiresAt`. The lease timeout from `LeaseGranted` is preserved (default 1 hour). The agent must call `extend_lease` periodically to keep the lease alive. If the agent stalls (crash, context overflow, etc.), the clock fires `LeaseExpired` after the timeout.

New `LeaseExtended` event type for the extend operation. New `POST /tasks/:id/extend-lease` endpoint and `extend_lease` MCP tool.

### Problem 3: No "working within session" retry

**Not a state machine concern.** The agent simply tries again within its session — different approach, re-read context, etc. The state machine stays in `active` condition throughout. The agent only calls `release_task` or `block_task` when it truly cannot proceed.

### Problem 4: Session log tracking across conversation turns

**Dashboard change, not state machine.** The claim endpoint already records `claimSessionId`, `claimSessionKey`, `claimedAt` in task metadata. The dashboard needs a UI link from task detail to session log viewer with the right offset.

### Problem 5: Cost tracking for autonomous agents

**Current behavior**: Cost is tracked via `AgentExited.reportedCost`, which increments `cost.consumed` in the reducer. Autonomous agents never submit `AgentExited`, so `cost.consumed` never increases. This means:
- Cost exhaustion never triggers
- The dashboard shows 0 cost for autonomous work
- Budget tracking is fiction

**Solution**: New `CostReported` event that can be submitted at any time during active work. Decoupled from lifecycle transitions — an agent can report cost mid-work without completing or releasing.

The MCP tools (`complete_task`, `release_task`, `block_task`) should accept an optional `cost` parameter and submit `CostReported` before the lifecycle event.

New `POST /tasks/:id/cost` endpoint and `report_cost` MCP tool.

### Problem 6: Dispatcher coexistence

**Not applicable for full cutover.** The dispatcher will be disabled via config flag (`DISPATCHER_ENABLED=false`). The dispatcher code stays in the codebase for reference and historical event compatibility, but the dispatch loop is skipped in the daemon.

### Problem 7: Model/effort selection

**Handled by OpenClaw config.** The agent's model is set by the OpenClaw agent config (`thinkingDefault` in openclaw.json5). The dispatcher's model skip list has no equivalent yet — if needed, the agent can read `data/model-skip-list.json` directly or the `list_available_tasks` response can include relevant metadata.

## New Event Types

### LeaseReleased

```typescript
interface LeaseReleased extends BaseEvent {
  type: "LeaseReleased";
  taskId: TaskId;
  fenceToken: number;
  reason: string;           // free-text from the agent
  phase: Phase;
  workPerformed: boolean;   // true = burn attempt, false = administrative release
}
```

Reducer: `active` or `leased` -> `ready`. If `workPerformed`, increment `attempts[phase].used`.
Validator: condition must be `active` or `leased`, fenceToken must match, phase must match.

### CostReported

```typescript
interface CostReported extends BaseEvent {
  type: "CostReported";
  taskId: TaskId;
  fenceToken: number;
  amount: number;   // cost units consumed since last report
  phase: Phase;
}
```

Reducer: `cost.consumed += amount`.
Validator: condition must be `active`, fenceToken must match, amount >= 0.

### LeaseExtended

```typescript
interface LeaseExtended extends BaseEvent {
  type: "LeaseExtended";
  taskId: TaskId;
  fenceToken: number;
  newLeaseExpiresAt: Timestamp;
}
```

Reducer: `leaseExpiresAt = newLeaseExpiresAt`.
Validator: condition must be `active`, fenceToken must match, `newLeaseExpiresAt > event.ts`.

## New Task Field

### readySince

```typescript
readySince: Timestamp | null;
```

Set to `event.ts` wherever `condition` transitions to `"ready"`:
- `applyLeaseReleased` (active/leased -> ready)
- `applyBackoffExpired` (retryWait -> ready)
- `applyPhaseTransition` (various -> *.ready)
- `applyTaskCreated` (initial analysis.ready)
- `applyTaskRevived` (terminal -> phase.ready)
- `applyBudgetIncreased` (exhausted -> ready)
- `applyWaitResolved` (waiting -> ready, if applicable)

Cleared (null) on any transition away from `ready`.

Useful for dashboards ("task unclaimed for 2 hours") and future alerting, even without the dispatcher fallback delay.

## Modified Existing Events

### LeaseGranted (changed)

Remove `attempts[phase].used += 1` from the reducer. LeaseGranted is now purely administrative — it sets the fence token, lease timeout, and transitions to `leased`. No attempt is burned.

The validator check for `attempts[phase].used < attempts[phase].max` on LeaseGranted remains — you still can't claim a task that has exhausted its attempt budget.

### AgentStarted (changed)

No longer clears `leaseExpiresAt`. The lease timeout from LeaseGranted is preserved. This means the clock will fire `LeaseExpired` if the agent doesn't extend its lease or complete/release the task within the timeout window.

### LeaseExpired (changed)

Now increments `attempts[phase].used += 1`. Previously, the attempt was pre-burned on LeaseGranted. Now it's burned here — a timeout is a genuine failure.

## Migration Strategy

### Snapshot-based cutover

Event-sourced systems can't change reducer semantics without affecting replay. Old `LeaseGranted` events incremented attempts; the new reducer doesn't. Replaying old events through the new reducer would produce different state.

**Solution**: Snapshot-based cutover.

1. **Before deploying**: Force a snapshot via `POST /snapshot` or CLI. This captures current state with correct attempt counts under old semantics.
2. **Deploy** new reducer code.
3. All events after the snapshot use new semantics.
4. Old events before the snapshot are captured in the snapshot state and never replayed through the new reducer.

This works because startup already does: load latest snapshot -> replay only events since snapshot. The snapshot is the "v1 epoch boundary."

**Operational step**: The deployment script must force a snapshot before restarting the daemon with new code. Add a `POST /snapshot` endpoint if one doesn't exist.

### Dispatcher disable

Set `DISPATCHER_ENABLED=false` in the daemon config. The dispatcher code stays — it's useful reference and historical events reference its types. The dispatch loop is simply skipped:

```typescript
if (config.dispatcherEnabled) {
  setInterval(() => dispatcher.runOnce(), config.dispatchIntervalMs);
}
```

## Known Issue: Claim atomicity

The claim endpoint submits LeaseGranted, AgentStarted, and MetadataUpdated as three separate `core.submit()` calls. If AgentStarted validation fails (unlikely but possible), the task is stuck in `leased` condition with no agent — a zombie.

`LeaseReleased` accepting `condition=leased` partially covers this (allows manual release). A proper fix would be a `core.submitBatch()` method with all-or-nothing semantics. This is a pre-existing issue, not introduced by this evolution, and can be addressed separately.

## File Reference

All files are relative to `/home/ubuntu/.openclaw/workspace/core/`:

| File | Purpose |
|------|---------|
| `core/types.ts` | All event types, Task interface, attempt budgets |
| `core/reducer.ts` | State machine — how each event mutates Task state |
| `core/validator.ts` | Validates events before they're applied (guards) |
| `core/clock.ts` | Time-driven events (BackoffExpired, LeaseExpired, TaskExhausted) |
| `core/scheduler.ts` | `isDispatchable()` — which tasks are ready for work |
| `core/index.ts` | Core API surface (submit, getTask, getDispatchable, tick) |
| `middle/http.ts` | HTTP API including claim/release/extend-lease/cost endpoints |
| `middle/dispatcher.ts` | Dispatcher (to be disabled, not deleted) |
| `middle/config.ts` | Config: MAX_CONCURRENT, lease timeouts, dispatcher enable flag |
| `middle/daemon.ts` | Daemon entry point: init, tick loop, dispatch loop |
| `middle/prompt.ts` | Prompt builder (used by dispatcher, may be useful for claim response) |

MCP server:

| File | Purpose |
|------|---------|
| `scripts/openclaw-mcp-server.mjs` | MCP tool server (delegate, claim_task, complete_task, etc.) |
| `.mcp.json` | MCP server config (loaded by OpenClaw agents) |

## Design Constraints

1. **97 core tests must pass**: The core state machine has extensive tests. Changes to reducer/validator/clock need corresponding test updates. Tests that assert attempt increment on LeaseGranted must be updated to reflect the new semantics.
2. **Session log is sacred**: Every task must have a traceable session log. The `claimSessionId` + `claimSessionKey` + `claimedAt` metadata pattern must be preserved.
3. **Lease mechanics are the concurrency primitive**: LeaseGranted/active is the lock. Extend it, don't replace it.
4. **Agent autonomy over system control**: Prefer solutions where the agent decides (when to retry, when to release, when to extend) over solutions where the system forces behavior.
5. **Event sourcing integrity**: Every state change is an event. No direct state mutation. New operations (extend lease, report cost) get their own event types.
6. **Snapshot migration**: Force a snapshot before deploying new reducer code. Document this as a deployment prerequisite.

## Implementation Order

1. **Core state machine changes** (Problems 1, 2, 5)
   - Remove attempt increment from LeaseGranted
   - Add LeaseReleased event (with workPerformed flag)
   - Add attempt increment to LeaseExpired
   - Preserve leaseExpiresAt in AgentStarted
   - Add LeaseExtended event
   - Add CostReported event
   - Add readySince field
   - Update all affected tests

2. **HTTP endpoints** (Problems 2, 5)
   - Update POST /tasks/:id/release to use LeaseReleased
   - Add POST /tasks/:id/extend-lease
   - Add POST /tasks/:id/cost
   - Add POST /snapshot (force snapshot)

3. **Disable dispatcher** (Problem 6)
   - Add DISPATCHER_ENABLED config flag
   - Skip dispatch loop when disabled

4. **MCP tools** (Problems 2, 5)
   - Add extend_lease tool
   - Add report_cost tool
   - Add optional cost parameter to complete_task, release_task, block_task

5. **Agent instructions** — IDENTITY.md / AGENTS.md updates teaching agents the autonomous work loop (extend lease, report cost, soft vs hard release)
