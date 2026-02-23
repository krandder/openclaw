# Lane Runtime Architecture Spec (v1)

Date: 2026-02-18  
Status: Draft for implementation  
Scope: OpenClaw task runtime redesign (continuous rollout, no big-bang)

## 1) Design Goals

- Support **recursive hierarchical tasks** with arbitrary depth (`depth=1..N`).
- Make execution deterministic and observable under concurrency.
- Use **cold context by default**; context is passed via durable metadata/artifacts.
- Preserve single-writer integrity for canonical task state.
- Keep rollout incremental and reversible.

---

## 2) Core Model

### 2.1 Task tree

Each task is a node in a hierarchy:
- Parent may have children (`A -> A-1..A-N`)
- Children may recursively have subchildren

### 2.2 Lanes

A **lane** is an execution stream bound to one task node at a time.

Global lane buckets:
1. **Active lanes**
2. **Runnable queue**
3. **Blocked/Waiting lanes**
   - waiting for human
   - waiting on dependencies

Blocked/waiting lanes do **not** count toward active capacity.

### 2.3 Ownership

- Every task node has one canonical `ownerSessionKey` at a time.
- Owner is reassignable (reset/retry/escalation), but reassignment must be explicit and logged.
- Top-level override is allowed (rare/exception path).

---

## 3) Context Policy

### 3.1 Default

- **Cold-only default** at runtime.
- No raw transcript carryover as implicit memory.

### 3.2 Context passing

Context is passed via task metadata/artifacts only:
- Inline payload (`context_blob`)
- Context loader instructions (`load_from` pointers)
- Durable summaries from prior attempts

### 3.3 Reset semantics

On trigger:
1. Write attempt summary to durable state
2. End lane session
3. Create new clean lane session
4. Resume from durable state + summary artifacts

Hard reset triggers:
- blocked/stuck
- scope/objective change
- repeated same failure pattern
- lock/ownership uncertainty
- safety/policy ambiguity
- stale/no-progress heartbeat breach
- active time cap breach

---

## 4) Hierarchical Review Semantics

### 4.1 Completion handshake

Child completion is two-stage:
1. Child owner sets `done_candidate`
2. Parent owner reviews and sets `accepted` or `rejected`

Parent acceptance is mandatory for all children.

### 4.2 Human role

- Human approval is rare and scoped to **depth=1** by default.
- Child questions route to parent owner; parent may relay to human.
- Human questions are **nonblocking by default** (for now).

---

## 5) Dispatcher / Queue Semantics

Dispatcher maintains global active capacity `N`:
- Keep exactly up to `N` active lanes.
- On every terminal/non-active transition, refill from runnable queue.
- Scheduler acts on lane states, not chat/session history.

Lane slot release events include:
- `accepted`
- `failed`
- `blocked`
- `waiting_human`
- `stale`
- `timed_out`
- `cancelled`

---

## 6) Heartbeat + Timebox Rules

### 6.1 Progress heartbeat

- If an active lane has **no progress message/delta for 10 minutes**:
  - mark lane `stale`
  - write summary/checkpoint
  - release slot
  - requeue with retry/backoff policy

### 6.2 Active runtime cap

- Lane must not be active **> 40 minutes** continuously (unless explicitly transitioned to waiting/blocked).
- On breach:
  - mark `timed_out`
  - write summary/checkpoint
  - release slot
  - route to retry/escalation policy

---

## 7) First-Class Split Action

Add explicit action:

`propose_split(taskId, children[], contracts[])`

Where each proposed child includes:
- `title`
- `goal`
- `inputs`
- `constraints`
- `validation criteria`
- optional `priority`

Flow:
1. Executor proposes split
2. Parent accepts/rejects
3. Accepted children are created and enqueued in runnable queue

Parallel structure and validation contracts are parent-governed.

---

## 8) State Machine (v1)

Task/lane statuses:
- `runnable`
- `active`
- `done_candidate`
- `accepted`
- `rejected`
- `blocked`
- `waiting_human`
- `stale`
- `timed_out`
- `failed`
- `cancelled`

Legal core transitions:
- `runnable -> active`
- `active -> done_candidate|blocked|waiting_human|stale|timed_out|failed|cancelled`
- `done_candidate -> accepted|rejected`
- `rejected -> runnable|cancelled`

---

## 9) Minimal Durable Schema (v1)

Per task node:
- `id`
- `parentId`
- `depth`
- `status`
- `ownerSessionKey`
- `contract`
- `metadata`
- `deadlines`

Per lane execution:
- `laneId`
- `taskId`
- `runId`
- `lockToken`
- `state`
- `startedAt`
- `heartbeatAt`
- `lastProgressAt`
- `retryCount`
- `resetCount`
- `summaryPath`

Per review:
- `doneCandidateBy`
- `acceptedBy`
- `rejectedReason`
- `approvedByHuman` (for depth=1 when required)

Per question event:
- `fromTaskId`
- `toParentTaskId`
- `blocking` (default `false`)
- `question`
- `suggestedFallback`
- `answer`
- `answeredAt`

---

## 10) Observability Requirements

Each task/lane must have a stable URL and default visibility.

At minimum show:
- current owner
- state
- last meaningful delta
- blocker/wait reason
- retries/resets
- artifacts/summaries
- live session stream (`tail -f` style)

---

## 11) Implementation Constraints

- Initial rollout can run fully on the **same orchestrator agent**.
- No requirement for multi-agent separation in v1 runtime.
- Maintain compatibility bridge with current Taskmaster flow during migration.

---

## 12) Migration Strategy (continuous)

1. Freeze contract + schema
2. Introduce lane state persistence (read-only shadow mode)
3. Add dispatcher with global `N` (non-authoritative)
4. Switch queue authority to dispatcher
5. Enable heartbeat/timebox transitions
6. Enable split action and parent review flow
7. Decommission legacy overlap-prone cron semantics

Every step must be reversible and auditable.

---

## 13) Open Questions (tracked)

- Parent-level timeout/inactivity SLA defaults (non-child lanes)
- Retry/backoff classes by error type
- Final human approval policy overrides (depth-based vs flag-based)
- Compatibility mapping to existing Taskmaster status fields
