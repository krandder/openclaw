# Parallelization Strategy (Hermes)

Goal: increase throughput without corrupting shared state.

This instance is optimized for *safe serial writes* to the Taskmaster workspace while allowing concurrent *read-only* monitoring and channel listeners.

## Current Model

- Exactly one "implementation" worker makes Taskmaster changes:
  - Cron job: `Task worker` (`a79546d4-b303-4bf5-938b-b972a6b2ebeb`)
  - Session target: `isolated`
  - Responsibilities:
    - Edit `.taskmaster/tasks/tasks.json`
    - Append `TASK_LOG.md`
    - Run `scripts/taskmaster_sync.py`

- Monitoring/reporting jobs should be deterministic and lightweight:
  - Progress ping (`ef5d92b1…`) reads Taskmaster state and sends concise updates.
  - Host safety monitor (`f882cf04…`) runs `scripts/host_safety_probe.py` and maintains `data/safe_mode.json`.

- Channel listeners (Telegram fallback, WhatsApp listener) should not mutate Taskmaster.

## Safety Controls

### 1) Single Writer Policy

Only the task worker should write to:
- `.taskmaster/tasks/tasks.json`
- `TASK_LOG.md`

If other jobs must write, they need explicit locking and a clear ownership model.

### 2) File-Locked Task Log Appends

Use `scripts/task_log_append.py` for appending to `TASK_LOG.md`.

This prevents malformed/concatenated records when multiple writers append concurrently.

### 3) Host Safe Mode Throttling

When `data/safe_mode.json` has `safeMode=true`, heavy work should stop.

- Gate/wrapper: `scripts/safe_mode_guard.py`
- Rationale: when disk/memory/load is unhealthy, continuing heavy LLM + filesystem activity makes recovery harder.

### 4) Session Isolation

Cron jobs run in `isolated` sessions where possible to avoid colliding with interactive/manual sessions.

## When To Parallelize

Parallelization is safe when work is:

- Read-only, or
- Writes only to disjoint paths (e.g., separate repos), and
- Uses locking when touching shared files.

Examples:
- Safe: running probes/health checks while the worker is coding.
- Risky: two workers editing the same Taskmaster JSON or appending to the same log without locks.

## Suggested Next Improvements

- Deterministic task selection + staleness detection (`T182`) to avoid spending too long on a meta-task.
- Cron payload linting (`T181`) so contract drift is caught before it causes repeated failures.
- Move stabilization reporting to non-LLM runners (`T189`) to reduce runtime variance.

## Sub-Agents (sessions_spawn)

This instance uses OpenClaw sub-agents for parallelizable research/analysis work.

Source of truth:
- `/home/ubuntu/.openclaw/workspace/AGENTS.md`

Key constraints:
- Sub-agents are configured read-only (no exec, no file writes, no OpenClaw control tools).
- The main Task worker remains the single writer for Taskmaster + logs.
