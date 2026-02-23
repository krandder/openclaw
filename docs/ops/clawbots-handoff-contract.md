# ClawBots Handoff Contract (Parent ↔ Sub-agent)

Date (UTC): 2026-02-18  
Owner task: T391

## 1) Roles and ownership
- **Parent worker (single writer):** owns all persistent mutations (`tasks.json`, `TASK_LOG.md`, `5WHY.md`, and repository file writes).
- **Sub-agent (read-only lane):** produces analysis/draft outputs only; no shell/exec, no file writes, no OpenClaw control tools, no external messaging.
- **Merge authority:** parent worker is the only authority that accepts/rejects and applies sub-agent output.

## 2) Handoff request schema (parent → sub-agent)
Each spawned lane must include these fields in the request text:
1. `taskId` (number) — parent task id.
2. `splitTaskId` (number, required for fanout) — unique child lane id.
3. `laneLabel` (string) — format `T<splitTaskId> <agent>`.
4. `objective` (string) — one concrete deliverable.
5. `constraints` (array) — explicit tool/behavior constraints.
6. `outputContract` (array) — required response sections.
7. `timeoutMinutes` (number) — maximum wait budget before fallback.
8. `acceptanceChecks` (array) — criteria parent will verify.

### Required constraints block
- No exec/shell commands.
- No file edits/writes/patch apply.
- No OpenClaw control tools.
- No external/channel messaging.

## 3) Completion payload schema (sub-agent → parent)
Sub-agent completion payload is valid only if it contains:
1. **Summary (5–10 lines)** of findings/work.
2. **Changes proposal** as unified diff text (`diff --git ...`) when code/doc edits are proposed.
3. **Explicit next steps** for parent to apply/verify.
4. **Risk/blocker note** if deliverable is partial.

If any required section is missing, parent marks output as incomplete and requests a corrected payload (or proceeds without merge).

## 4) Session mapping contract
Immediately after each `sessions_spawn`, parent must record mapping:

```bash
python3 scripts/agent_map_update.py \
  --task-id <TASK_ID> \
  --sub-task-id <SPLIT_ID> \
  --session-key <CHILD_SESSION_KEY> \
  --label "T<SPLIT_ID> <agent>" \
  --agent-id <agent>
```

Rules:
- One agent per split lane per run.
- Never map two agents to the same `splitTaskId` in one run.

## 5) Timeout and fallback policy
- **Primary channel:** completion message delivered into parent worker session.
- **Timeout trigger:** no completion payload by `timeoutMinutes`.
- **Fallback behavior:**
  1. Parent continues best-effort without child output.
  2. Parent logs explicit blocker/partial status in `TASK_LOG`.
  3. Parent does not claim merged changes without in-session payload evidence.

## 6) Acceptance contract for parent closeout
Parent can mark lane complete only when all are true:
- Deliverable artifact exists or change is applied by parent.
- Completion payload satisfies schema (or parent performed equivalent direct work).
- `TASK_LOG` contains concise evidence + next step.
- Task status persistence verified by re-reading `tasks.json`.

## 7) Non-goals
- Sub-agent autonomous writes to shared state.
- Bot-to-bot free-form chatter without task-lane binding.
- Cross-channel user messaging from sub-agent lanes.

## 8) Minimal request template
```text
taskId: <id>
splitTaskId: <id>
laneLabel: T<id> <agent>
objective: <single concrete deliverable>
constraints:
- no exec/shell
- no file writes
- no OpenClaw control tools
- no external messaging
outputContract:
- 5–10 line summary
- unified diff text if proposing changes
- explicit next steps
- blocker note if partial
timeoutMinutes: <N>
acceptanceChecks:
- schema complete
- evidence sufficient for parent merge
- next steps actionable
```
