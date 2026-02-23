# Auto Task Execution Research

_Research date: 2026-02-22_

## 1. Existing Infrastructure

### OpenClaw Cron System
- **Location:** `/home/ubuntu/.openclaw/cron/jobs.json`
- Version 1 format, supports `agentTurn` and `systemEvent` payloads
- Currently 3 jobs (all disabled): Daily GTD check-in, WhatsApp followups, financial reminder
- Execution model: Isolated sessions with configurable wakeMode (`next-heartbeat` or `now`)

### TaskMaster State Format
- **Location:** `.taskmaster/tasks/tasks.json` (nested `{"master": {"tasks": []}}`)
- Task statuses: pending, in-progress, blocked, stuck, backlog, review, done
- Includes priority, dependencies, subtasks, metadata with agentId/timestamps

### Worker/Spawning Scripts (Current)
1. **taskmaster_spawn_wrapper.py** — Creates tasks + delegates to sub-agents
2. **taskmaster_update_status.py** — Updates task status atomically, logs to TASK_LOG.md
3. **task_log_append.py** — Structured audit trail in TASK_LOG.md

### What Was Tried Before (Archived)
Two guard systems were attempted and archived:

**A) task_worker_cadence_guard.py** — Timing-based liveness monitor
- Triggered on overdue/stale worker conditions
- Kicked worker via `worker_kick.py`
- **Archived because:** Timing-based triggering is brittle (drift, clock skew)

**B) task_worker_envelope_guard.py** (1065 lines) — Full production-grade contract
- Required workers to emit `TASK_ENVELOPE: {json}` with status
- Managed lane leases, session resets, escalation on repeated failures
- **Archived but:** Contains valuable patterns for Phase 2+

### Known Failure Patterns
1. **Worker cadence instability (T29):** Tasks stuck in-progress with no TASK_LOG entries
2. **Worker hang without envelope (T263, T210, T274):** Stuck beyond 40m timebox, no recovery
3. **Context overflow crashes:** Model context exhaustion in isolated worker sessions

---

## 2. Three Implementation Approaches

### Option A: Simple Cron Loop (~200 lines, 1-2 days)

**Concept:** Periodic Python script that polls tasks.json, picks highest-priority pending task with satisfied dependencies, spawns isolated session, waits for completion, updates status.

| Pros | Cons |
|------|------|
| Works with existing OpenClaw cron | No lane system constraints |
| No new runtime components | Max 1 task at a time |
| Easy to debug and test | Polling latency tied to cron interval |
| Immediate implementation | Won't detect envelope failures automatically |

### Option B: Systemd Timer (OS-native precision)

**Concept:** systemd `.service` + `.timer` files for worker execution.

| Pros | Cons |
|------|------|
| Native OS scheduling, no drift | Requires /etc/systemd write access |
| System restart resilience | Decoupled from OpenClaw message routing |
| journalctl integration | Doesn't integrate with session/model pinning |
| Parallel timers for different lanes | Manual setup on each instance |

### Option C: Hybrid Lane + Cron (Production-grade, 500+ lines)

**Concept:** Full Phase 4 lane dispatcher with claim/lease semantics, concurrent execution, envelope contract enforcement.

| Pros | Cons |
|------|------|
| Full Phase 4 semantics | Highest complexity |
| Supports parallel execution | 3-4 weeks to stabilize |
| Lease prevents duplicates | Overkill for sequential tasks |
| Observability ready | Requires deep lane semantics understanding |

---

## 3. Recommendation: Option A + Upgrade Path to C

### Rationale
- **Immediate gain:** Get automatic execution working within 1 week
- **Future-proof:** Design compatible with Phase 4 lane dispatcher
- **Risk mitigation:** Start simple, add complexity only when needed

### Phased Rollout

#### Phase 1: Simple Loop (Week 1-2)
- `scripts/simple_task_worker.py` (~200 lines)
- Polls pending tasks every 2-5 minutes
- Selects by (priority, task_id) with dependency checks
- Spawns isolated OpenClaw session
- Awaits TASK_ENVELOPE output
- Updates status via taskmaster_update_status.py
- Add cron job to jobs.json (every 3 minutes)

**Acceptance criteria:**
1. 3+ consecutive pending tasks execute to done
2. Zero duplicate executions
3. All status updates atomic
4. Cron job healthy in `cron list`

#### Phase 2: Envelope Contract + Guards (Week 3)
- Validate worker output contains TASK_ENVELOPE JSON
- Extract taskId, status, blocker from envelope
- Auto-kick on deadline exceeded
- Retry on missing envelope

#### Phase 3: Lane-Aware Dispatcher (Month 2-3, if needed)
**Trigger:** Need for parallel execution or frequent lease conflicts
- Full Phase 4 claim/lease/cap semantics
- Concurrent execution (cap: 2 active lanes)
- Fairness + priority blending

### Risk Mitigation

| Risk | Mitigation |
|------|-----------|
| Task stuck in worker forever | 5-min timeout per task; auto-kick every 10 min |
| Duplicate task execution | Atomic pending→in-progress before worker starts; run-id dedup |
| Worker output unparseable | Require TASK_ENVELOPE; fail with NO_REPLY if missing |
| Cascade of failures | Stop after >3 consecutive errors; emit alert |
| Interfere with manual execution | Check not already in-progress before claiming |
| Context overflow | Limit to 1 task/run; session resets between iterations |
