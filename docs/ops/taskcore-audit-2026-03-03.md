# Taskcore Audit — 2026-03-03

Investigation into why the agent fleet was stuck (no tasks dispatching, zombie
active tasks, exhausted reviews). Uncovered three runtime blockers and a broader
pattern of half-implemented features in the taskcore state machine and middle
layer.

## Fleet Status at Investigation Start

| Condition | Count | Description |
|-----------|-------|-------------|
| done | 601 | Completed tasks |
| ready | 82 | Waiting to dispatch — **none dispatching** |
| exhausted | 22 | Ran out of budget, paused |
| active | 13 | Supposedly running — **all zombies** |

736 total tasks. The fleet had done significant work but ground to a complete halt.

---

## Root Cause #1: Zombie "active" Tasks (13 tasks)

**Symptom**: 13 tasks stuck in `condition: active` with `lastAgentExitAt: null`,
last updated Feb 27-28 (3-4 days stale).

**Root cause**: No startup reconciliation after daemon restart.

The zombie reaper in `core/clock.ts:108-113` requires all four conditions:

```
condition === "active"       ✓  (true)
leasedTo !== null            ✓  (e.g. "orchestrator")
leaseExpiresAt === null      ✓  (cleared on AgentStarted)
lastAgentExitAt !== null     ✗  (NULL — never set)
```

When the daemon restarts, the in-memory `activeRuns` map is lost. The new daemon
has no knowledge of old agent processes, so `AgentExited` events are never
submitted. Without `lastAgentExitAt`, the clock reaper's condition is never
satisfied.

**Gap**: There is no startup reconciliation — the daemon doesn't scan for tasks
in `active` condition that have no corresponding live process on boot.

**Fix needed**: On daemon startup, scan all tasks with `condition === "active"`.
For any that have no entry in the `activeRuns` map, submit `RetryScheduled`
events to move them to `retryWait`.

**Files**:
- `core/clock.ts:108-127` — zombie reaper logic
- `core/reducer.ts:283-299` — `AgentStarted` / `AgentExited` handlers
- `middle/daemon.ts:94-105` — tick loop (no startup scan)
- `middle/dispatcher.ts:586-624` — `activeRuns` map (in-memory, lost on restart)

---

## Root Cause #2: "ready" Tasks Not Dispatching (82 tasks) — FIXED

**Symptom**: 82 tasks in `condition: ready`, dispatcher running (health endpoint
showed `dispatchable: 82`), but zero dispatches occurring.

**Root cause**: Every ready task had `contextBudget: 0`. The `LeaseGranted`
validator (`core/validator.ts:452`) requires `contextBudget` to be a positive
integer. Every dispatch attempt failed silently:

```
[dispatcher] LeaseGranted failed for T<id>: Context budget must be a positive integer.
```

The field was initialized to `0` in the reducer (`core/reducer.ts:128,176,232`)
and never set to a positive value. The dispatcher passed `task.contextBudget`
directly into `LeaseGranted` without a fallback.

**Fix applied** (2026-03-03):
- `middle/dispatcher.ts:662` — `contextBudget: task.contextBudget || config.defaultContextBudget`
- `middle/analysis.ts:58` — same fallback
- `middle/config.ts` — added `defaultContextBudget` config (default: 200, env: `DEFAULT_CONTEXT_BUDGET`)
- All 83 tests pass after fix
- Daemon restarted; dispatching resumed immediately (T641 dispatched within 15s)

**Deeper issue**: `contextBudget` is validated but **never enforced** — see
"Half-Implemented Features" below.

---

## Root Cause #3: Exhausted Tasks in Review (22 tasks)

**Symptom**: 22 tasks stuck in `review.exhausted` condition.

**Root cause**: Review attempts exhaust the attempt budget (default: 6 max) when
reviewer agents crash or fail repeatedly. Each dispatch increments
`attempts.review.used` regardless of outcome. After 6 failed attempts, the clock
emits `TaskExhausted`.

Contributing factors:
- Cost budget is shared across phases — review doesn't get a fresh allocation
- Reviewer model is hardcoded to `claude-sonnet-4-6` (dispatcher.ts:676)
- Context overflow from large execution artifacts
- Rate limiting / API errors

**Fix**: `POST /tasks/:id/budget` with:
```json
{
  "attemptBudgetIncrease": { "review": { "max": 12 } },
  "costBudgetIncrease": 50,
  "reason": "Increase budget for review phase"
}
```

The `BudgetIncreased` event auto-transitions `exhausted` -> `ready` when budget
is sufficient (reducer.ts:649-677).

**Systemic fix needed**: Either increase default review budget, give review phase
a separate cost allocation, or make the review agent more resilient.

---

## Half-Implemented Features

Investigation revealed a pattern: features were specced into the type system and
validator but the wiring between "stored on task" and "actually enforced" was
never completed.

### High Severity

#### `contextBudget` — validated but never enforced

- **Defined**: `core/types.ts:165` (Task), `core/types.ts:218` (LeaseGranted)
- **Validated**: `core/validator.ts:452` — must be positive integer
- **Stored**: `core/reducer.ts:267` — written on LeaseGranted
- **Read by**: nothing — never consumed by any middleware, agent, or prompt
- **Impact**: Was a production blocker. Fixed with fallback default, but the
  field itself serves no purpose.

#### `contextIsolation` — defined but never enforced

- **Defined**: `core/types.ts:90` (IsolationRule), `core/types.ts:164` (Task)
- **Populated**: from `reviewConfig.isolationRules` during task creation
- **Enforced by**: nothing — agents can access any context during review
- **Impact**: Review isolation is a fiction. If isolation matters for review
  integrity, this is a real gap.

### Medium Severity

#### `TaskFailed` event — handler exists, never emitted

- **Defined**: `core/types.ts:382-387`, handler at `core/reducer.ts:605-619`
- **Emitted by**: nothing in production code
- **Replaced by**: `TaskExhausted` (recoverable via `BudgetIncreased`)
- **Impact**: Dead code. `TaskFailed` would set `terminal: "failed"` (permanent),
  while `TaskExhausted` sets `condition: "exhausted"` (recoverable). The
  permanent failure path is unreachable.

#### `"decompose"` status — stub endpoint

- **Defined**: `middle/http.ts:521` — accepts `"decompose"` in status updates
- **Returns**: HTTP 501 Not Implemented
- **Impact**: Task decomposition feature is advertised in the API but doesn't work.

#### `writeRuntimeFile` / `appendLifecycle` — write-only exports

- **Writes**: `executor_runtime.json` and `task_run_lifecycle.jsonl`
- **Read by**: nothing consumes these files
- **Impact**: Disk I/O on every dispatch cycle for data nobody reads.

#### `notifyInformed` — duplicated implementation

- **Defined**: `middle/dispatcher.ts:250-279` AND `middle/http.ts:731-750`
- **Impact**: Two copies with subtle differences. Bug fixes must be applied twice.

### Low Severity

#### `failureDigestVersion` — dead field

- **Defined**: `core/types.ts:152`
- **Always**: 0 — never incremented, never read

#### Status nudge mechanism — untested

- **Defined**: `middle/dispatcher.ts:989-1052`
- **Tested by**: nothing — no test coverage
- **Risk**: May be silently broken

#### `/attention/telegram` endpoint — never called

- **Defined**: `middle/http.ts:1081-1135`
- **Called by**: nothing — no cron, no timer, no hook

#### Review evidence — stale after re-execution

- **Defined**: `middle/prompt.ts:149-170`
- **Issue**: After changes-requested cycles, review prompt shows evidence from
  the first execution attempt, not the most recent one.

---

## Actions Taken

1. **Fixed contextBudget dispatch blocker** — dispatcher now uses
   `config.defaultContextBudget` (200) when task has `contextBudget: 0`
2. **Added `defaultContextBudget` to config** — tunable via `DEFAULT_CONTEXT_BUDGET` env var
3. **Restarted daemon** — dispatch resumed immediately
4. **Cleaned up gateway model aliases** — removed 11 broken `difficulty-*`
   aliases and dead `anthropic/claude-3-7-sonnet` from `openclaw-config/base.json5`
5. **Added all 9 agents to gateway config** — with real model IDs and 2-level
   fallback chains
6. **Merged openclaw-config into colony repo** — for backup and change tracking

## Still Needed

- [ ] Startup reconciliation for zombie active tasks (root cause #1)
- [ ] Bulk budget increase for 22 exhausted review tasks (root cause #3)
- [ ] Decide on `contextBudget`: remove validation or wire to enforcement
- [ ] Wire `contextIsolation` to actual isolation or remove it
- [ ] Delete `TaskFailed` event type or wire it to something
- [ ] Implement decompose status or remove the stub
- [ ] Deduplicate `notifyInformed`
- [ ] Clean up dead fields (`failureDigestVersion`)
