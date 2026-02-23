# T393 — ClawBots Inter-communication: Verification Checklist + Runbook Wiring

Date: 2026-02-23 (UTC)
Task: T393
Parent: T365 (ClawBots inter-communication)
Depends on: T390 (baseline), T391 (handoff contract), T392 (anti-loop + escalation)

---

## 1. Completion Checklist for T365 Child Outputs

### T390 — Baseline + guardrails inventory

| Check | Status | Evidence |
|-------|--------|----------|
| Single-writer rule documented | PASS | `t390-clawbots-intercom-baseline.md` §1 |
| Role boundaries defined (parent vs sub-agent) | PASS | §2 |
| Canonical result channel identified | PASS | §3: in-session completion payloads |
| Deterministic task selection documented | PASS | §4 |
| Evidence-first logging rule | PASS | §5 |
| Blocker escalation trigger defined | PASS | §6 |
| No cross-bot chatter rule | PASS | §7 |
| Gaps identified with child task mapping | PASS | 3 gaps → T391, T392, T393 |

### T391 — Handoff contract spec

| Check | Status | Evidence |
|-------|--------|----------|
| Parent/sub-agent roles and ownership defined | PASS | `clawbots-handoff-contract.md` §1 |
| Request schema with all 8 required fields | PASS | §2: taskId, splitTaskId, laneLabel, objective, constraints, outputContract, timeoutMinutes, acceptanceChecks |
| Required constraints block specified | PASS | §2: no exec, no writes, no control tools, no messaging |
| Completion payload schema (4 sections) | PASS | §3: summary, changes proposal, next steps, risk/blocker |
| Session mapping contract | PASS | §4: agent_map_update.py with one-agent-per-lane rule |
| Timeout and fallback policy | PASS | §5: parent continues, logs blocker, no merge without evidence |
| Acceptance contract (4 conditions) | PASS | §6: artifact exists, schema satisfied, TASK_LOG evidence, tasks.json verified |
| Non-goals explicitly stated | PASS | §7 |
| Minimal request template provided | PASS | §8 |

### T392 — Anti-loop + escalation policy

| Check | Status | Evidence |
|-------|--------|----------|
| Anti-loop rules (6 mandatory) | PASS | `clawbots-anti-loop-policy.md` §Loop-prevention rules |
| Human-gated replies rule | PASS | Rule 1 |
| Ignore bot-authored messages rule | PASS | Rule 2 |
| One-command/one-reply rule | PASS | Rule 3 |
| Turn ownership token mechanism | PASS | Rule 4: `TURN=<bot>:<nonce>` |
| No cross-bot DMs rule | PASS | Rule 5 |
| Fail-closed in groups rule | PASS | Rule 6 |
| Allowed/disallowed channels enumerated | PASS | 3 allowed, 2 disallowed |
| Escalation trigger conditions | PASS | 2 consecutive runs OR >1 business day |
| One-ask escalation format | PASS | `dependency-escalation-protocol.md`: 7 required fields |
| Worker escalation procedure (6 steps) | PASS | §Worker Procedure |
| SLA defaults by priority | PASS | 8h/24h/48h |
| Escalation verification checklist | PASS | 6 items |
| Operational checks for new bot lanes | PASS | 5 items |

### T393 — This task (verification + wiring)

| Check | Status | Evidence |
|-------|--------|----------|
| Completion checklist for all children | PASS | This document §1 |
| Cross-references wired into docs | PASS | This document §2 |
| Runbook integration matrix | PASS | This document §3 |

---

## 2. Cross-Reference Wiring

The ClawBots inter-communication suite consists of 5 operational documents. This section maps how they reference each other and which operational contexts they apply to.

### Document inventory

| Doc | Path | Owner task | Purpose |
|-----|------|-----------|---------|
| Baseline | `docs/ops/t390-clawbots-intercom-baseline.md` | T390 | Current-state assessment + gap identification |
| Handoff contract | `docs/ops/clawbots-handoff-contract.md` | T391 | Parent ↔ sub-agent message schema + ownership |
| Anti-loop policy | `docs/ops/clawbots-anti-loop-policy.md` | T392 | Loop prevention rules for bot channels |
| Escalation protocol | `docs/ops/dependency-escalation-protocol.md` | T392 | Blocker escalation format + SLA |
| Verification + wiring | `docs/ops/t393-clawbots-verification-checklist-runbook-wiring.md` | T393 | This file — completion gate + integration |

### Reference graph

```
T390 baseline
  ├── references → T391 handoff contract (gap → spec)
  ├── references → T392 anti-loop policy (gap → spec)
  └── references → T393 verification (gap → checklist)

T391 handoff contract
  ├── used by → task executor (spawning sub-agents)
  ├── used by → task worker (accepting completion payloads)
  └── referenced by → T392 anti-loop (channel constraints)

T392 anti-loop policy
  ├── used by → all bot agents (channel behavior rules)
  ├── references → T391 handoff contract (session mapping)
  └── contains → escalation protocol (blocker handling)

T393 verification (this file)
  └── integrates → all of the above (completion gate)
```

---

## 3. Runbook Integration Matrix

When an operator encounters a situation, this matrix identifies which docs to consult:

| Situation | Primary doc | Secondary doc |
|-----------|-------------|---------------|
| Spawning a new sub-agent | Handoff contract §2, §4, §8 | Anti-loop §Allowed channels |
| Sub-agent timed out | Handoff contract §5 | Escalation protocol §Worker Procedure |
| Bot responding to another bot | Anti-loop §Loop-prevention rules | — |
| Enabling a new bot in a channel | Anti-loop §Operational checks | Handoff contract §7 (non-goals) |
| Task blocked for 2+ runs | Escalation protocol §Trigger + §One-Ask | Anti-loop §Escalation policy |
| Reviewing sub-agent output | Handoff contract §3, §6 | — |
| Bot loop detected in production | Anti-loop §Rules 1-6 | Baseline §7 |
| Dependency owner unknown | Escalation protocol §Ownership Model | — |
| Adding TURN token to shared lane | Anti-loop §Rule 4 | Handoff contract §4 |
| Closing a task after sub-agent work | Handoff contract §6 (acceptance) | Baseline §5 (evidence-first) |

---

## 4. Operational Readiness Gate

Before declaring the ClawBots inter-communication framework operational, all of the following must be true:

- [x] Baseline documented (T390)
- [x] Handoff contract specified with request/response schema (T391)
- [x] Anti-loop rules defined for all channel types (T392)
- [x] Escalation protocol with SLA defaults (T392)
- [x] Completion checklist validates all children (T393 — this file)
- [x] Cross-references are wired between all docs (T393 — this file)
- [x] Runbook integration matrix maps situations to docs (T393 — this file)
- [ ] First real sub-agent handoff executed using the contract (runtime validation — future)
- [ ] TURN token tested in a shared channel (runtime validation — future)

**Status: 7/9 checks pass. Remaining 2 are runtime validations that require live execution.**

---

## 5. Next Steps

1. **Runtime validation**: Execute a real sub-agent handoff using the T391 contract template and capture evidence.
2. **TURN token test**: Test the turn ownership mechanism in a shared Telegram/Discord channel.
3. **Runbook link from AGENTS.md**: Add a "ClawBots inter-comm" section to `AGENTS.md` or `team/DELEGATION.md` pointing to these docs.
4. **Incident retrospective**: After the first blocked-dependency escalation, review whether the protocol worked as designed and update if needed.
