# ClawBots Inter-Communication Verification Checklist (T393)

Purpose: enforce deterministic acceptance criteria for child/sub-agent outputs before parent-worker merge or status transitions.

## 1) Child output minimum contract (required)
- [ ] Output includes a **5–10 line summary** of what was done.
- [ ] If code changes are proposed, output includes a **unified diff** (`diff --git ...`) as plain text.
- [ ] Output includes **explicit next steps** for the parent worker.
- [ ] Output avoids external messaging and does not request unsafe side effects.

## 2) Parent-worker validation gates (before merge/apply)
- [ ] Parent confirms task/split-task mapping exists for the child session.
- [ ] Parent confirms result arrived in-session (canonical result channel).
- [ ] Parent validates proposal scope matches assigned task id/split id.
- [ ] Parent records evidence in `TASK_LOG.md` (action, evidence, status, blocker/next).

## 3) Blocker handling gates
- [ ] If required deliverable parts are missing, mark as incomplete and request rerun/refinement.
- [ ] If no completion payload arrives in timeout window, mark explicit blocker with dependency.
- [ ] If same blocker repeats for 2 runs, create/update `5WHY.md` incident and set task `blocked`.

## 4) Acceptance-to-done gate
A task can be moved to `done` only if:
- [ ] Acceptance criteria in task description/test strategy are satisfied.
- [ ] Status persistence in `.taskmaster/tasks/tasks.json` is re-read and verified.
- [ ] One concise durable `TASK_LOG` entry is appended with next step.

## 5) Runbook wiring references
- Worker orchestration constraints: `AGENTS.md`
- Split/fanout controls: `docs/worker-subagent-parallelism.md`
- Anti-loop and channel controls: `docs/clawbots-anti-loop-policy.md`
- Systemic-incident policy: `5WHY.md`
- Source of truth tasks: `.taskmaster/tasks/tasks.json`

## Quick operator check (copy/paste)
- [ ] summary(5–10)
- [ ] diff-if-code
- [ ] explicit next steps
- [ ] mapped session/task
- [ ] TASK_LOG evidence appended
- [ ] blocker policy applied if missing/degraded result
