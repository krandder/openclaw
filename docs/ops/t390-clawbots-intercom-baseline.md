# T390 — ClawBots Inter-communication Baseline

Date (UTC): 2026-02-18
Parent task: T365

## Current-state best-practice baseline
1. **Single writer for shared state**: only one worker updates `tasks.json`, `TASK_LOG.md`, and `5WHY.md`.
2. **Clear role boundaries**: parent planner delegates read-only research/drafts; parent applies merges and status transitions.
3. **Canonical result channel**: treat in-session completion payloads as source of truth for spawned agents.
4. **Deterministic task selection**: avoid task starvation and meta-task monopolies via strict selection order.
5. **Evidence-first logging**: each state transition must include concise evidence + next step in `TASK_LOG.md`.
6. **Blocker escalation**: repeated blocker signatures trigger 5WHY incident + blocked state transition.
7. **No cross-bot chatter loops**: prevent bot-to-bot external messaging unless explicitly scoped.

## Immediate gaps to close in child tasks
- Formalize a lane contract for inter-bot handoffs (inputs/outputs, timeout, ownership).
- Add anti-loop communication rules for multi-bot channels.
- Define verification checklist for child task completion payload quality.

## Proposed child execution lanes
- T390: Baseline + guardrails inventory (this file).
- T391: Handoff contract spec (message schema, ownership, timeout policy).
- T392: Anti-loop and escalation policy for bot-to-bot channels.
- T393: Verification checklist + runbook integration for future tasks.

## Next step
Draft `docs/clawbots-handoff-contract.md` with an explicit request/response schema and timeout fallback behavior.
