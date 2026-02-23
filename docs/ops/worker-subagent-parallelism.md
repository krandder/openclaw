# Worker sub-agent parallelism (Task worker)

Goal: increase throughput without corrupting shared state.

## When to spawn sub-agents
Spawn sub-agents only when ALL are true:
- The selected task has a meaningful **read-only** sub-step (research, repo exploration, option analysis, drafting a diff as text).
- The work is expected to take >2 minutes or benefits from parallel viewpoints (e.g., "research" + "coder").
- Host is **not** in safe-mode (safe_mode_guard.py returned CLEAR).

Do **not** spawn sub-agents for:
- Simple deterministic edits you can do directly in <2 minutes.
- Any task that requires directly editing shared state from multiple actors.

## Hard limits / guardrails
- Max concurrent sub-agents: **2** (this host is 2 vCPU).
- Sub-agents are **read-only**: no file writes, no exec/shell, no OpenClaw control tools, no external messaging.
- Every sub-agent request must specify:
  - Deliverable format (5–10 line summary + unified diff text if proposing code).
  - Paths to inspect.
  - Constraints (no writes/exec).
  - A time budget (<=15 minutes).

## Merge checklist (parent worker)
1. Wait for sub-agent result(s).
2. Validate outputs are actionable:
   - Summary is specific.
   - Any diff is a real unified diff with file paths.
   - Next steps are explicit.
3. Apply changes **only in the parent worker** (single writer).
4. Run the smallest verification step available (lint/test/command).
5. Record evidence in TASK_LOG.

## Suggested spawn patterns
- `researcher`: docs/design tradeoffs, reading logs, writing runbook drafts.
- `coder`: codebase search, propose patch as diff, test strategy.

## Dashboard linkage
If a task spawns sub-agents, ensure the worker records/maintains taskId→session label mapping (see task-dashboard agent_map.json) so the dashboard can show who is running.
