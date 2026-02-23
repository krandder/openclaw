# Lane System — High-Level Spec

Date: 2026-02-19
Status: Working high-level spec (runtime + current operational behavior)

---

## 1) Purpose

The lane system is the execution control plane for Taskmaster work. It exists to make task execution:
- deterministic,
- auditable,
- concurrency-safe,
- and resilient under long-running autonomous operation.

It replaces ad-hoc “pick a task and run” behavior with explicit lane lifecycle, ownership, and capacity semantics.

---

## 2) Core Concepts

## 2.1 Task tree
- Tasks are hierarchical (`depth 1..N`).
- Parent tasks may have child tasks (`splitTaskIds`), and children can recursively split.

## 2.2 Lane
- A lane is an execution stream bound to one task path at a time.
- Canonical lane path format:
  - root: `T<id>`
  - child: `T<id>/<child>` (recursively extendable)

## 2.3 Buckets (global queue model)
The runtime classifies work into:
1. **Active lanes** (currently consuming capacity)
2. **Runnable queue** (eligible to start)
3. **Blocked/Waiting lanes** (not eligible)

Blocked/waiting lanes do not count as active capacity consumption.

## 2.4 Ownership
- Every active task/lane has one effective owner session at a time.
- Ownership changes are explicit and logged.
- Root-level unblock/override authority is human by policy; child-level unblock is parent-lane authority.

---

## 3) Scheduling and Capacity

- Runtime enforces a global active-lane cap `N`.
- On lane release/terminal transition, dispatcher refills from runnable queue.
- Scheduling decisions must be state-driven (task/lane state), not implicit transcript memory.

---

## 4) Context Model

## 4.1 Default
- **Cold context by default**.
- No implicit reliance on warm transcript carryover for child lanes.

## 4.2 Context passing
Context should be passed through durable task artifacts/metadata:
- structured context blob,
- explicit loader pointers (`load_from`),
- attempt summaries/checkpoints.

## 4.3 Reset semantics
On reset/retry:
1. Persist summary/checkpoint,
2. close current lane run,
3. start clean session/run,
4. resume from durable context.

---

## 5) Lifecycle and State Semantics

## 5.1 Canonical lane/task lifecycle (target model)
- `runnable`
- `active`
- `done_candidate`
- `accepted` / `rejected`
- `blocked`
- `waiting_human`
- `stale`
- `timed_out`
- `failed`
- `cancelled`

## 5.2 Legacy/Taskmaster status compatibility (current dashboard reality)
Current task statuses also include:
- `pending`
- `in-progress`
- `backlog`
- `review`
- `done`
- `blocked`
- `stuck`

Operational mapping intent:
- `pending` ≈ queued/runnable
- `in-progress` ≈ active lane claimed
- `review` ≈ done candidate awaiting acceptance gate
- `done` only after review/acceptance gate (unless explicit force override with reason)

---

## 6) Lease/Claim Contract

Lane execution is guarded by lease semantics:
- lane claim required to transition into active work,
- lease heartbeat used to prove liveness,
- stale/expired leases are reclaimable,
- lane release required at end-of-cycle/finalization.

Current policy includes explicit lane lease files and release behavior for `T<id>` (including child lane paths).

---

## 7) Parent/Child and Review Contract

## 7.1 Child completion handshake
1. Child reports completion (`done_candidate` equivalent),
2. parent lane accepts/rejects,
3. only accepted child completion counts as terminal success.

## 7.2 Split contract
- Parallelism is allowed only for explicit split subgoals.
- Parent must declare child IDs (`splitTaskIds`).
- Each sub-agent/lane must bind to a distinct split sub-task lane.

---

## 8) Time and Health Guardrails

- **Stale threshold:** no meaningful progress delta for configured window (design target: 10m).
- **Active cap:** continuous active runtime cap (design target: 40m).
- Breach handling: checkpoint summary, release slot, requeue/escalate per policy.

Current operations also enforce end-of-cycle safety behavior where lanes may be auto-blocked (`lane_cycle_end_auto_block`) until explicit unblock authority acts.

---

## 9) Evidence and Audit Requirements

For each lane run, system should make auditable:
- selected task/lane,
- owner session,
- lease status,
- tool calls + outputs,
- status transitions,
- blocker reason,
- summary artifact,
- next action.

Dashboard and logs should expose this without requiring manual JSONL archaeology.

---

## 10) Data Surfaces (current implementation)

Representative runtime/state surfaces:
- `data/lane-runtime/leases.json` (active/released lease state)
- `data/lane-runtime/run_task_map.jsonl` (run↔task mapping)
- `data/lane-runtime/control.json` (runtime controls)
- `data/task-dashboard/agent_map.json` (task↔session mapping)
- `data/task-dashboard/state.json` / `state.lastgood.json` (dashboard export)
- `.taskmaster/tasks/tasks.json` (canonical task state)
- `TASK_LOG.md` (durable evidence log)

---

## 11) Current-phase Policies (as observed)

- Pending→in-progress transition is guarded by active lane claim in current phase-4 guardrails.
- Done gating expects review stage unless forced with explicit reason.
- End-of-cycle default can auto-block lane, requiring parent/human unblock decision.

---

## 12) Migration Intent

Migration path is incremental and reversible:
1. shadow lane model (read-only),
2. invariant checks + observability,
3. dispatcher authority ramp-up,
4. heartbeat/timebox enforcement,
5. split/review contract enforcement,
6. legacy overlap-prone behavior retirement.

---

## 13) Definition of “Healthy Lane Runtime”

A healthy lane runtime means:
- no ambiguous task ownership,
- no active work without lease,
- explicit evidence for each transition,
- bounded concurrency and bounded run duration,
- parent-governed split parallelism,
- deterministic recovery from stalls/timeouts,
- operator can explain any task run from one page.
## 14) Task Backlog (lane system recovery)

Last updated: 2026-02-20T03:45:30Z

L-01 (DONE): Wire worker selection to deterministic picker + auto-claim
- Update worker runbook to invoke task_picker with LANE_AUTO_CLAIM=1 and consume its JSON output as the single source of truth for selected task.
- Ensure selection evidence is always recorded in run_task_map.jsonl before any task work.
- Use picker output to inform plan/schedule; avoid manual re-pick unless picker fails.

L-02 (DONE): Add lane heartbeat per worker run
- Add a guard that heartbeats active lease for selected lane every run and on long-running steps.
- Record heartbeat events in run_task_map.jsonl for audit.
- Implemented lane_heartbeat.py + worker payload call (2026-02-19).

L-03 (DONE): Add lane transition audit lines
- Append TASK_LOG entries for selected/claimed/in-progress/done transitions with runId/lanePath.
- Guarantee one transition line per status change.

L-04 (DONE): Stale lease reclamation guard
- Added scripts/lane_lease_reclaim.py to reclaim expired active leases and emit run_task_map stale_reclaimed events.
- Task worker now runs lane_lease_reclaim.py pre-dispatch (grace 30s).
- Dashboard lane evidence panel reflects stale_reclaimed run_task_map entries.

L-05 (DONE): Dispatcher idempotency + no-spin
- Added scripts/task_picker_idempotent.py to enforce no-spin selection filtering using recent run_task_map streaks.
- Records dispatch_filtered events with reason + blockCount and updates lane-runtime replay_keys.json lastDecision.
- Task worker now invokes task_picker_idempotent.py as authoritative picker command.

L-06 (PENDING): Lane capacity + concurrency enforcement
- Enforce active-lane cap before claiming new lanes.
- Block new claims when cap exceeded; emit queue diagnostic.

L-07 (PENDING): Parent/child acceptance gate
- For splitTaskIds, ensure child completion only finalizes after parent acceptance.
- Emit acceptance/rejection evidence per child.

L-08 (PENDING): Dashboard lane ownership matrix
- Display ownerSessionKey, lease TTL, and runId per lane in /tasks/<id> view.
- Highlight missing/expired leases.

L-09 (PENDING): Safe-mode disk cleanup guard
- Automatic cleanup of known large artifacts before safe-mode triggers.
- Log cleanup actions with disk usage before/after.

L-10 (PENDING): Selection contract validator
- Validate that selected task is runnable (deps done, not blocked) at selection time.
- If invalid, move to blocked with clear dependency and continue.

L-11 (PENDING): Worker summary artifact standardization
- Require per-run summary artifact (JSON) with selected task, actions, blockers, next step.
- Keep in data/lane-runtime/run_summaries/.

L-12 (PENDING): Integration test for lane dispatcher
- Add a test script that simulates pending -> in-progress -> done transitions with leases.
- Validate run_task_map.jsonl entries and no duplicate claims.


L-13 (DONE): Reliability loop v1 (strict run envelope + continuation trigger)
- Added machine envelope contract for Task worker with statuses: done | blocked | continue | pivot.
- Added scripts/task_worker_envelope_guard.py to enforce hard rule (missing/invalid envelope => runtime_error) and append deterministic run_task_map + TASK_LOG evidence.
- Integrated worker_kick with envelope guard force-kick hints for continue/pivot and runtime_error retry.
- Updated Task worker payload timeoutSeconds to 480 (<8m budget).
- Updated safe/timebox behavior to avoid WARN-only safe-mode deadlocks in this loop (critical-only block path for worker contract).

L-14 (PENDING): TaskMaster spawn wrapper + parent/child mapping
- Build taskmaster_spawn wrapper that creates/updates child TaskMaster tasks and records session mapping in agent_map/run_task_map.
- Keep parent-driven control only (parent asks children), no child-initiated orchestration.
- Add acceptance merge contract so child completion becomes parent-visible dashboard evidence and TASK_LOG transition lines.
