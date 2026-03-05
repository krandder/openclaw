# Task: Evolve Taskcore State Machine for Autonomous Agents

## Objective

Modify the taskcore core state machine for full cutover to autonomous agents. Agents claim tasks via MCP tools, work on them across persistent sessions, extend leases, report cost, and manage their own lifecycle. The dispatcher is disabled.

## Background

Read `/home/ubuntu/.openclaw/workspace/docs/design/autonomous-agent-taskcore-evolution.md` first. It contains the full architectural context, current state machine behavior, identified problems, and solutions.

The MCP tools and HTTP endpoints for claim/release are already built and working. What needs to change is the core state machine and supporting infrastructure.

## Prerequisites

### Snapshot before deployment

The reducer semantics are changing (LeaseGranted no longer increments attempts). Event-sourced replay of old events through the new reducer would produce incorrect state. Before deploying:

1. Force a snapshot: `POST /snapshot` (add this endpoint if it doesn't exist)
2. Deploy new code
3. All events after the snapshot use new semantics

The existing startup flow (load snapshot -> replay events since snapshot) handles this naturally.

## Deliverables

### 1. Remove attempt increment from LeaseGranted

In `core/reducer.ts`, in `applyLeaseGranted` (~line 268):

```typescript
// REMOVE this line:
t.attempts[event.phase].used += 1;
```

LeaseGranted is now purely administrative. The validator check for `attempts[phase].used < attempts[phase].max` on LeaseGranted stays — you still can't claim an exhausted task.

### 2. Add LeaseExpired attempt increment

In `core/reducer.ts`, in `applyLeaseExpired` (~line 273):

```typescript
function applyLeaseExpired(state, event, task) {
  const t = deepCloneTask(task);
  t.condition = "retryWait";
  t.leasedTo = null;
  t.leaseExpiresAt = null;
  t.attempts[task.phase!].used += 1;   // NEW: burn attempt on timeout
  t.retryAfter = event.ts;
  t.updatedAt = event.ts;
  state.tasks[t.id] = t;
}
```

A timeout is a genuine failure — the agent stalled without releasing or completing.

### 3. New LeaseReleased event type

In `core/types.ts`, add the interface:

```typescript
export interface LeaseReleased extends BaseEvent {
  type: "LeaseReleased";
  taskId: TaskId;
  fenceToken: number;
  reason: string;
  phase: Phase;
  workPerformed: boolean;
}
```

Add `LeaseReleased` to the `Event` union type.

In `core/reducer.ts`, add `applyLeaseReleased`:

```typescript
function applyLeaseReleased(state: SystemState, event: Extract<Event, { type: "LeaseReleased" }>, task: Task): void {
  const t = deepCloneTask(task);
  t.condition = "ready";
  t.leasedTo = null;
  t.leaseExpiresAt = null;
  t.lastAgentExitAt = null;
  t.retryAfter = null;
  t.readySince = event.ts;
  if (event.workPerformed) {
    t.attempts[event.phase].used += 1;
  }
  t.updatedAt = event.ts;
  state.tasks[t.id] = t;
}
```

Add the case to the switch in `applyEvent`.

In `core/validator.ts`, add validation:

```
case "LeaseReleased":
  - requires condition = "active" or "leased"
  - requires fenceToken matches task.currentFenceToken
  - requires phase matches task.phase
```

### 4. New CostReported event type

In `core/types.ts`, add:

```typescript
export interface CostReported extends BaseEvent {
  type: "CostReported";
  taskId: TaskId;
  fenceToken: number;
  amount: number;
  phase: Phase;
}
```

Add `CostReported` to the `Event` union type.

In `core/reducer.ts`, add `applyCostReported`:

```typescript
function applyCostReported(state: SystemState, event: Extract<Event, { type: "CostReported" }>, task: Task): void {
  const t = deepCloneTask(task);
  t.cost.consumed += Math.max(0, event.amount);
  t.updatedAt = event.ts;
  state.tasks[t.id] = t;
}
```

In `core/validator.ts`, add validation:

```
case "CostReported":
  - requires condition = "active"
  - requires fenceToken matches task.currentFenceToken
  - requires amount >= 0
```

### 5. New LeaseExtended event type

In `core/types.ts`, add:

```typescript
export interface LeaseExtended extends BaseEvent {
  type: "LeaseExtended";
  taskId: TaskId;
  fenceToken: number;
  newLeaseExpiresAt: Timestamp;
}
```

Add `LeaseExtended` to the `Event` union type.

In `core/reducer.ts`, add `applyLeaseExtended`:

```typescript
function applyLeaseExtended(state: SystemState, event: Extract<Event, { type: "LeaseExtended" }>, task: Task): void {
  const t = deepCloneTask(task);
  t.leaseExpiresAt = event.newLeaseExpiresAt;
  t.updatedAt = event.ts;
  state.tasks[t.id] = t;
}
```

In `core/validator.ts`, add validation:

```
case "LeaseExtended":
  - requires condition = "active"
  - requires fenceToken matches task.currentFenceToken
  - requires newLeaseExpiresAt > event.ts
```

### 6. Preserve leaseExpiresAt in AgentStarted

In `core/reducer.ts`, in `applyAgentStarted` (~line 283):

```typescript
function applyAgentStarted(state, event, task) {
  const t = deepCloneTask(task);
  t.condition = "active";
  t.currentSessionId = event.agentContext.sessionId;
  // REMOVED: t.leaseExpiresAt = null;
  // leaseExpiresAt is preserved from LeaseGranted
  t.updatedAt = event.ts;
  state.tasks[t.id] = t;
}
```

The claim endpoint sets `leaseTimeout: 3_600_000` (1 hour) on LeaseGranted. The clock will fire `LeaseExpired` if the agent stalls. The agent must call `extend_lease` to keep the lease alive during long work.

### 7. Add readySince field

In `core/types.ts`, add to the Task interface:

```typescript
readySince: Timestamp | null;
```

In `core/reducer.ts`, set `t.readySince = event.ts` wherever `t.condition` is set to `"ready"`:

- `applyLeaseReleased` (already included above)
- `applyBackoffExpired`
- `applyPhaseTransition` (for transitions to `*.ready`)
- `applyTaskCreated` (initial `analysis.ready`)
- `applyTaskRevived`
- `applyBudgetIncreased` (if it transitions `exhausted -> ready`)
- `applyWaitResolved` (if applicable)

Clear `readySince = null` wherever condition transitions away from `"ready"` (e.g., in `applyLeaseGranted` where condition becomes `"leased"`).

### 8. Update POST /tasks/:id/release to use LeaseReleased

In `middle/http.ts`, the existing `handleRelease` function currently submits a `RetryScheduled` event. Change it to submit `LeaseReleased`:

```typescript
function handleRelease(core: Core): RouteDef["handler"] {
  return async (_req, params, body) => {
    const taskId = params["id"]!;
    const b = body as { reason?: string; workPerformed?: boolean; cost?: number };
    const task = core.getTask(taskId);

    if (!task) return { status: 404, body: { error: "not_found" } };
    if (task.terminal) return { status: 409, body: { error: "terminal" } };
    if (task.condition !== "active" && task.condition !== "leased") {
      return { status: 409, body: { error: "not_active", message: `condition=${task.condition}` } };
    }

    const now = Date.now();

    // Report cost if provided
    if (b.cost && b.cost > 0) {
      const costEvent: CostReported = {
        type: "CostReported",
        taskId,
        ts: now,
        fenceToken: task.currentFenceToken,
        amount: b.cost,
        phase: task.phase!,
        source: { type: "middle", id: "http" },
      };
      const costResult = core.submit(costEvent);
      if (!costResult.ok) {
        return { status: 422, body: { error: "cost_failed", message: costResult.error } };
      }
    }

    const release: LeaseReleased = {
      type: "LeaseReleased",
      taskId,
      ts: now,
      fenceToken: task.currentFenceToken,
      reason: b.reason ?? "agent released task",
      phase: task.phase!,
      workPerformed: b.workPerformed ?? false,
      source: { type: "middle", id: "http" },
    };

    const result = core.submit(release);
    if (!result.ok) {
      return { status: 422, body: { error: "submit_failed", message: result.error } };
    }

    return { status: 200, body: { released: true, taskId } };
  };
}
```

### 9. Add POST /tasks/:id/extend-lease endpoint

In `middle/http.ts`, add route and handler:

```typescript
{ method: "POST", pattern: "/tasks/:id/extend-lease", handler: handleExtendLease(core) },
```

```typescript
function handleExtendLease(core: Core): RouteDef["handler"] {
  return async (_req, params, body) => {
    const taskId = params["id"]!;
    const b = body as { duration?: number };
    const task = core.getTask(taskId);

    if (!task) return { status: 404, body: { error: "not_found" } };
    if (task.condition !== "active") {
      return { status: 409, body: { error: "not_active" } };
    }

    const now = Date.now();
    const duration = b.duration ?? 3_600_000; // default 1 hour

    const extend: LeaseExtended = {
      type: "LeaseExtended",
      taskId,
      ts: now,
      fenceToken: task.currentFenceToken,
      newLeaseExpiresAt: now + duration,
      source: { type: "middle", id: "http" },
    };

    const result = core.submit(extend);
    if (!result.ok) {
      return { status: 422, body: { error: "submit_failed", message: result.error } };
    }

    return { status: 200, body: { extended: true, taskId, leaseExpiresAt: now + duration } };
  };
}
```

### 10. Add POST /tasks/:id/cost endpoint

In `middle/http.ts`, add route and handler:

```typescript
{ method: "POST", pattern: "/tasks/:id/cost", handler: handleCostReport(core) },
```

```typescript
function handleCostReport(core: Core): RouteDef["handler"] {
  return async (_req, params, body) => {
    const taskId = params["id"]!;
    const b = body as { amount: number };
    const task = core.getTask(taskId);

    if (!task) return { status: 404, body: { error: "not_found" } };
    if (task.condition !== "active") {
      return { status: 409, body: { error: "not_active" } };
    }
    if (typeof b.amount !== "number" || b.amount < 0) {
      return { status: 400, body: { error: "invalid_amount" } };
    }

    const costEvent: CostReported = {
      type: "CostReported",
      taskId,
      ts: Date.now(),
      fenceToken: task.currentFenceToken,
      amount: b.amount,
      phase: task.phase!,
      source: { type: "middle", id: "http" },
    };

    const result = core.submit(costEvent);
    if (!result.ok) {
      return { status: 422, body: { error: "submit_failed", message: result.error } };
    }

    return { status: 200, body: { reported: true, taskId, totalConsumed: core.getTask(taskId)!.cost.consumed } };
  };
}
```

### 11. Disable dispatcher

In `middle/config.ts`, add:

```typescript
dispatcherEnabled: process.env.DISPATCHER_ENABLED !== "false",
// Default true for safety during migration. Set DISPATCHER_ENABLED=false to disable.
```

In `middle/daemon.ts`, skip the dispatch loop when disabled:

```typescript
if (config.dispatcherEnabled) {
  setInterval(() => dispatcher.runOnce(), config.dispatchIntervalMs);
} else {
  console.log("[daemon] Dispatcher disabled (DISPATCHER_ENABLED=false)");
}
```

### 12. Add POST /snapshot endpoint

In `middle/http.ts`, add:

```typescript
{ method: "POST", pattern: "/snapshot", handler: handleSnapshot(core) },
```

```typescript
function handleSnapshot(core: Core): RouteDef["handler"] {
  return async () => {
    core.saveSnapshot();
    return { status: 200, body: { snapshot: true, sequence: core.getState().sequence } };
  };
}
```

This is needed for the migration cutover (force snapshot before deploying new reducer) and useful operationally.

### 13. MCP tools

In `scripts/openclaw-mcp-server.mjs`, add:

**extend_lease** tool:
```javascript
{
  name: "extend_lease",
  description: "Extend the lease on a claimed task to prevent timeout. Call this periodically while working on a task.",
  inputSchema: {
    type: "object",
    properties: {
      task_id: { type: "string", description: "Task ID" },
      duration: { type: "number", description: "Lease duration in milliseconds (default: 3600000 = 1 hour)" }
    },
    required: ["task_id"]
  }
}
// Implementation: POST /tasks/:id/extend-lease { duration }
```

**report_cost** tool:
```javascript
{
  name: "report_cost",
  description: "Report cost consumed while working on a task. Call this before completing or releasing.",
  inputSchema: {
    type: "object",
    properties: {
      task_id: { type: "string", description: "Task ID" },
      amount: { type: "number", description: "Cost units consumed" }
    },
    required: ["task_id", "amount"]
  }
}
// Implementation: POST /tasks/:id/cost { amount }
```

Update existing `release_task` tool to accept `workPerformed` and `cost` parameters:
```javascript
{
  name: "release_task",
  inputSchema: {
    type: "object",
    properties: {
      task_id: { type: "string" },
      reason: { type: "string" },
      work_performed: { type: "boolean", description: "True if genuine work was done (burns an attempt). Default false." },
      cost: { type: "number", description: "Cost consumed before releasing (optional)" }
    },
    required: ["task_id"]
  }
}
```

Update `complete_task` and `block_task` to accept optional `cost` parameter.

### 14. Tests

Write tests for all new behavior in `core/test/`. Key test cases:

**LeaseGranted changes:**
- LeaseGranted does NOT increment `attempts[phase].used`
- Update all existing tests that assert attempt count after LeaseGranted

**LeaseReleased:**
- Happy path: `active -> ready`, attempts unchanged (workPerformed=false)
- Hard release: `active -> ready`, attempts += 1 (workPerformed=true)
- From leased condition: `leased -> ready` (before AgentStarted)
- Validation: rejects wrong fenceToken, wrong phase, wrong condition (e.g., retryWait)
- Claim -> release -> reclaim: attempt count stays at 0
- Claim -> release -> claim -> release -> claim: attempt count stays at 0
- readySince set correctly after release

**LeaseExpired changes:**
- LeaseExpired now burns attempt: `attempts[phase].used += 1`
- Update existing LeaseExpired tests

**AgentStarted changes:**
- leaseExpiresAt is NOT cleared (preserved from LeaseGranted)
- Update existing AgentStarted tests

**CostReported:**
- Happy path: `cost.consumed` increases by amount
- Validation: rejects non-active task, wrong fenceToken, negative amount
- Multiple reports accumulate correctly

**LeaseExtended:**
- Happy path: `leaseExpiresAt` updated
- Validation: rejects non-active task, wrong fenceToken, newLeaseExpiresAt in the past

**readySince:**
- Set on TaskCreated, BackoffExpired, PhaseTransition to *.ready, LeaseReleased
- Cleared when condition transitions away from ready (LeaseGranted -> leased)

**Integration scenarios:**
- Full lifecycle: claim -> extend -> report cost -> complete (0 attempts burned)
- Failed lifecycle: claim -> no extend -> clock fires LeaseExpired (1 attempt burned)
- Mixed: 2 soft releases + 1 hard release + 1 timeout = 2 attempts burned
- Exhaustion: enough hard releases to hit attempt max -> TaskExhausted fires
- Cost exhaustion: enough CostReported to exceed budget -> TaskExhausted fires

## Existing test patterns

Look at `core/test/reducer.test.ts` and `core/test/scenarios.test.ts` for patterns. Tests use `node:test` (`describe`/`it`/`assert`). They create a Core instance, submit events, and assert task state.

Run tests with:
```bash
cd /home/ubuntu/.openclaw/workspace/core
npx tsx --test core/test/*.test.ts
```

## What NOT to change

- Don't delete the dispatcher code (keep for reference and historical event compat)
- Don't change `RetryScheduled` behavior (still valid for internal use, e.g., orphaned task recovery)
- Don't change `BackoffExpired` or `TaskExhausted` clock logic
- Don't change the `TaskCreated` flow
- Don't modify any dashboard code
- Don't change the phase transition table
- Don't remove `AgentExited` from the type system (historical events reference it)

## File locations

All relative to `/home/ubuntu/.openclaw/workspace/core/`:

| File | Change |
|------|--------|
| `core/types.ts` | Add LeaseReleased, CostReported, LeaseExtended interfaces + to Event union. Add readySince to Task. |
| `core/reducer.ts` | Remove attempt increment from applyLeaseGranted. Add attempt increment to applyLeaseExpired. Add applyLeaseReleased, applyCostReported, applyLeaseExtended. Stop clearing leaseExpiresAt in applyAgentStarted. Set readySince in all ready-transition paths. |
| `core/validator.ts` | Add LeaseReleased, CostReported, LeaseExtended validation cases. |
| `middle/http.ts` | Update handleRelease to use LeaseReleased. Add handleExtendLease, handleCostReport, handleSnapshot. |
| `middle/config.ts` | Add dispatcherEnabled flag. |
| `middle/daemon.ts` | Conditionally skip dispatch loop. |
| `scripts/openclaw-mcp-server.mjs` | Add extend_lease, report_cost tools. Update release_task, complete_task, block_task with cost param. |
| `core/test/*.test.ts` | Update existing tests + add new tests for all deliverables. |

## Definition of done

1. `npx tsx --test core/test/*.test.ts` — all tests pass (existing updated + new)
2. LeaseGranted does not increment attempts
3. LeaseExpired increments attempts
4. `POST /tasks/:id/release` uses LeaseReleased (task goes to ready, attempt not burned by default)
5. `POST /tasks/:id/release` with `workPerformed=true` burns an attempt
6. `POST /tasks/:id/extend-lease` works (updates leaseExpiresAt via LeaseExtended event)
7. `POST /tasks/:id/cost` works (increments cost.consumed via CostReported event)
8. AgentStarted preserves leaseExpiresAt (does not clear it)
9. Tasks that stall (no extend, no release) get LeaseExpired by the clock (attempt burned)
10. Claim -> release -> reclaim cycle does not exhaust attempt budget
11. readySince tracked correctly on all ready-transition paths
12. `POST /snapshot` endpoint exists and works
13. `DISPATCHER_ENABLED=false` skips the dispatch loop
14. MCP tools extend_lease and report_cost are registered and functional
