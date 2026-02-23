# Dependency Escalation Protocol (CEO Ops Lane)

## Purpose
Convert recurring blockers into a single clear dependency ask with explicit owner, SLA, and verification so execution can continue without noise.

## Trigger Conditions
Escalate when any condition is true:
1. Same blocker signature appears in **2 consecutive worker runs** for a task.
2. A blocker prevents acceptance criteria for >1 business day.
3. Dependency owner is unknown or ambiguous.

## One-Ask Escalation Format
Use exactly one dependency request per blocker cycle:

- **Task ID:** `T###`
- **Blocker signature:** short stable code (e.g., `missing_chat_id`, `fork_rpc_unavailable`)
- **Impact:** what cannot proceed
- **Dependency required:** concrete artifact/action needed
- **Owner:** one named person/team
- **SLA:** due date/time in UTC
- **Verification:** objective check that unblocks task
- **Fallback:** safe alternate path if SLA misses

### Message Template
```
Dependency request — T###
Blocker: <signature>
Impact: <what is blocked>
Need: <exact dependency artifact/action>
Owner: <name/team>
SLA (UTC): <YYYY-MM-DD HH:MM>
Verification: <how we confirm unblock>
Fallback if missed: <safe fallback>
```

## Worker Procedure
1. Detect recurring blocker (count=2 consecutive runs).
2. Create/update incident in `5WHY.md` with root cause and controls.
3. Mark task `blocked` in Taskmaster with blocker + dependency details.
4. Append one TASK_LOG line with `blocker_count=2`, incident id, owner, SLA, and required dependency.
5. Move to next runnable task in same run.
6. Do not repeat escalation unless blocker state materially changes.

## Ownership Model
- **Task owner:** current worker lane handling the task.
- **Dependency owner:** external person/system that can satisfy the ask.
- **Escalation owner:** CEO ops lane (this protocol) ensures ask quality and dedup.

## SLA Defaults
- Critical-path/high-priority tasks: 8h
- Medium priority: 24h
- Low priority: 48h

Adjust only when dependency lead time is known.

## Verification Checklist
Before logging escalation, confirm all are present:
- [ ] blocker signature is stable and specific
- [ ] dependency ask is singular and actionable
- [ ] owner is explicit (no “someone/team” ambiguity)
- [ ] SLA is UTC timestamp
- [ ] verification condition is objective
- [ ] fallback is safe and non-destructive

## Evidence Expectations
A complete escalation cycle should leave:
1. Taskmaster status transition (`in-progress` → `blocked`) with blocker details.
2. `TASK_LOG.md` entry containing blocker count, incident id, owner, SLA.
3. Incident record in `5WHY.md`.
4. Optional runbook link if dependency class is recurring.
