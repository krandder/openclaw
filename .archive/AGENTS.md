# AGENTS.md (Hermes AWS Instance)

Goal: safely increase throughput by using OpenClaw sub-agents (via `sessions_spawn`) without corrupting shared state or overloading the host.

## Definitions

- Main worker (single writer): the `Task worker` cron job.
  - Owns writes to:
    - `/home/ubuntu/.openclaw/workspace/.taskmaster/tasks/tasks.json`
    - `/home/ubuntu/.openclaw/workspace/TASK_LOG.md`
    - `/home/ubuntu/.openclaw/workspace/5WHY.md`
    - `/home/ubuntu/.openclaw/workspace/DECISIONS.md` (append-only durable decision log)
- Sub-agents: background sessions started with `sessions_spawn`.
  - Policy: sub-agents are **read-only** on this host by default (see `tools.subagents.tools.deny` in `~/.openclaw/openclaw.json`).

## Decision logging (durable)

If a run produces a *decision* (a choice that should persist across sessions/crons), the main worker must append a short entry to `DECISIONS.md` and link it from the TASK_LOG evidence when relevant.

## Task-first execution policy (worker)

When a non-trivial issue arrives in chat, the worker must create/update explicit Taskmaster task(s) **before** deep in-chat solving.

Minimum contract:
- Problem is represented as a task with clear title/description/priority/dependencies.
- Status transitions are durable (`pending -> in-progress -> done/blocked`) and reflected in `TASK_LOG.md`.
- Work is executed against that task (not as ad-hoc chat-only reasoning).
- If scope branches, split into explicit child tasks before fanout.

Acceptance checklist:
- [ ] Task exists in `.taskmaster/tasks/tasks.json` for the issue.
- [ ] A `start` evidence line exists in `TASK_LOG.md` when execution begins.
- [ ] Completion is verifiable via artifact/test/log evidence.
- [ ] If blocked, blocker/dependency is explicit and task status is `blocked`.

## Parallelizable Tasks Rubric

Parallelize when the sub-agent output can be consumed as text, without directly mutating shared state:
- Research, reading, summarization (docs/specs/codebase exploration)
- Design options/tradeoffs, test strategy drafts, risk lists
- Patch drafting as **unified diff text** (main worker applies)
- Log forensics and hypothesis generation

Do NOT parallelize when any of the following is true:
- Requires editing shared state (`tasks.json`, `TASK_LOG.md`, `5WHY.md`)
- Requires modifying shared repos/files on disk (unless explicitly isolated)
- Host is in safe-mode (`/home/ubuntu/.openclaw/workspace/data/safe_mode.json` has `safeMode=true`)
- The work is short (<2 minutes) and deterministic

## Concurrency Budget (Backpressure)

This host is small (2 vCPU). Concurrency is capped to avoid timeouts/OOM:
- `agents.defaults.maxConcurrent = 2`
- `agents.defaults.subagents.maxConcurrent = 2`

Rule: never try to run more than 2 sub-agents at once.

## How To Use `sessions_spawn`

When starting a parallelizable step:
1. Check safe-mode:
   - If `safeMode=true`, do not spawn sub-agents.
2. Spawn 1 sub-agent (or 2 max if truly independent) with:
   - A label: `T<id> <short>`
   - A clear deliverable and format.
   - Constraints:
     - **No exec/shell**, **no file writes/patch apply**, **no OpenClaw control tools** (enforced by config).
     - Do not send any external messages.
3. In the parent, continue with other runnable work (don’t block waiting).

Recommended agent targets (cross-agent subagents):
- `researcher`: docs/design/readme/runbook drafting
- `coder`: codebase exploration + diff drafting
- `ops`: configs/runbooks/operational checklists (read-only on this host)

## Cancellation / Cleanup Rules

- If a sub-agent is still running after 20 minutes, do not spawn additional work for the same task.
  - Split scope or pick another task.
- If a sub-agent result is stale (task changed materially), ignore it; do not re-run more than twice.
- Sub-agent sessions should auto-archive (see `agents.defaults.subagents.archiveAfterMinutes`).

## Output Contract (What Sub-Agents Must Return)

Every sub-agent response must include:
- A 5–10 line summary
- If proposing code changes: a unified diff (`diff --git ...`) as text
- Explicit next steps for the main worker to apply/verify
