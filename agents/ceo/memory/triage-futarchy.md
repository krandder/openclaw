# Futarchy Protocol Workstream — Triage Plan

**Task:** T506
**Date:** 2026-02-23
**Analyst:** analyst

---

## Summary

- **Total futarchy tasks found:** 77 (including done)
- **Done:** 46
- **Non-done tasks triaged:** 31
- **Recommend ACTIVATE:** 14 tasks across 4 epics
- **Recommend CLOSE (obsolete):** 3 tasks
- **Recommend BACKLOG (deprioritize):** 5 tasks
- **Recommend KEEP BLOCKED (needs human):** 3 tasks
- **Recommend KEEP PENDING (has unresolved deps):** 6 tasks (activate when parents unblock)

---

## Epics Identified

### Epic A: FAOSale Dashboard (T373-T377)
**Priority:** HIGH — ships visible value (CEO can see token/sale status on-chain)
**Status:** Ready to start. Parent planner T361 is done. All 5 child tasks are pending with no blockers.

### Epic B: Proposal 22 Analysis (T370-T372)
**Priority:** HIGH — strategic decision-making for the active proposal
**Status:** Ready to start. No dependencies. Research-only tasks.

### Epic C: Bonds Alignment + TownHall Integration (T362, T378-T381, T383-T385)
**Priority:** MEDIUM — needed for production but depends on decisions from Epic B
**Status:** T362 (parent planner) is blocked with no structured blocker. Children T378-T381 and T383-T385 are pending.

### Epic D: Arbitration Testing & Launch Gate (T99, T101, T197, T470-T478)
**Priority:** MEDIUM-LOW — long chain of dependencies, several need on-chain events or human decisions
**Status:** Foundation tasks (T99, T101) are blocked waiting for a resolved futarchy proposal on Gnosis. Downstream T470-T478 form a strict sequential chain.

### Standalone: T145 (ERC-8004 research), T287 (futarchy hooks commit), T455 (SnapshotLinkRegistry admin panel)

---

## Per-Task Assessment

### Epic A: FAOSale Dashboard

| Task | Status | Assessment | Recommendation |
|------|--------|-----------|----------------|
| T373 | pending | Contract/state inventory on Gnosis. No blockers. Research task. | **ACTIVATE** → assign analyst |
| T374 | pending | Data model + refresh policy. Depends on T373 output. | **ACTIVATE** after T373 |
| T375 | pending | Backend read adapter. Implementation task. | **ACTIVATE** → assign coder, after T374 |
| T376 | pending | UI panels. Implementation task. | **ACTIVATE** → assign coder, after T375 |
| T377 | pending | Verification + runbook. | **ACTIVATE** → assign analyst, after T376 |

**Execution order:** T373 → T374 → T375 → T376 → T377 (strict waterfall — each feeds the next)
**Estimated effort:** T373 (analyst, 1 session), T374 (analyst, 1 session), T375 (coder, 2 sessions), T376 (coder, 2 sessions), T377 (analyst, 1 session)

### Epic B: Proposal 22 Analysis

| Task | Status | Assessment | Recommendation |
|------|--------|-----------|----------------|
| T370 | pending | Capture current-state facts. Research task — needs on-chain reading + docs review. | **ACTIVATE** → assign analyst |
| T371 | pending | Alternatives + trade-off scorecard. Depends on T370 facts. | **ACTIVATE** after T370 |
| T372 | pending | Recommendation + execution plan. Needs human sign-off. | **ACTIVATE** after T371, reviewer=human |

**Execution order:** T370 → T371 → T372 (strict waterfall)
**Note:** T372 needs CEO/human review before downstream work proceeds.

### Epic C: Bonds Alignment + TownHall Integration

| Task | Status | Assessment | Recommendation |
|------|--------|-----------|----------------|
| T362 | blocked | Parent planner, no structured blocker. Can be unblocked — T361 (FAOSale parent) is done. | **UNBLOCK** → set pending, assign analyst |
| T378 | pending | Inventory bond data paths. Research. | **ACTIVATE** after T362 unblocked |
| T379 | pending | Define canonical bond schema. Research + design. | **ACTIVATE** after T378 |
| T380 | pending | Implement adapter changes. Code task. | **ACTIVATE** → assign coder, after T379 |
| T381 | pending | Verification + runbook. | **ACTIVATE** after T380 |
| T383 | pending | TownHall bonds-in-proposals design mapping. T382 (inventory) done. | **ACTIVATE** → assign analyst |
| T384 | pending | Implementation plan + patch. Depends on T383. | **ACTIVATE** → assign coder, after T383 |
| T385 | pending | Verification checklist. | **ACTIVATE** after T384 |

**Execution order:** Two parallel tracks:
- Track C1 (Bonds): T362 → T378 → T379 → T380 → T381
- Track C2 (TownHall): T383 → T384 → T385
- Track C2 can start immediately (T382 inventory is done). Track C1 needs T362 unblocked first.

### Epic D: Arbitration Testing & Launch Gate

| Task | Status | Assessment | Recommendation |
|------|--------|-----------|----------------|
| T99 | blocked | Phase 7 Space tests. Was done in TASK_LOG (T100-T111 completed Phase 8 + PR merged). Tests exist. | **CLOSE** — work was completed as part of T100-T111, PR #7 merged |
| T101 | blocked | Phase 8 fork tests. Blocked on resolved futarchy proposal on Gnosis (CTF payoutDenominator > 0). This is an EXTERNAL blocker — no agent can resolve it. | **KEEP BLOCKED** — needs on-chain event. File structured blocker per T389 protocol. |
| T197 | blocked | Replace DEPLOYER with Ownable2Step. Small code change, no real blocker. | **UNBLOCK** → set pending, assign coder |
| T470 | pending | Prove arbitration safety E2E. Depends on T99 (close), T101 (blocked), T145 (blocked). | **KEEP PENDING** — blocked by T101 chain |
| T471 | pending | Phase 8 test confidence. Depends on T101. | **KEEP PENDING** — blocked by T101 |
| T472 | pending | Hard launch gate. Depends on T99, T101. | **KEEP PENDING** — blocked by T101 |
| T473 | pending | Deploy real contracts on Gnosis. Depends on T470-T472. | **KEEP PENDING** — deep dependency chain |
| T474 | pending | Evolve TownHall for arbitration. Depends on T473. | **KEEP PENDING** — deep dependency chain |
| T475 | pending | Locate TownHall PR in sx-monorepo. Depends on T474. | **KEEP PENDING** — deep dependency chain |
| T476 | pending | Evaluate futarchy-web → interface migration. Depends on T475. | **BACKLOG** — too many layers deep, speculative |
| T477 | pending | Barebones trading panel. Depends on T476. | **BACKLOG** — too many layers deep, speculative |
| T478 | pending | Live proposal intelligence view. Depends on T474, T475. | **BACKLOG** — too many layers deep, speculative |

### Standalone Tasks

| Task | Status | Assessment | Recommendation |
|------|--------|-----------|----------------|
| T145 | blocked | ERC-8004 research. No structured blocker. Was parked during stabilization sprint. Pure research — agent-resolvable. | **UNBLOCK** → set pending, assign analyst |
| T287 | blocked | Commit futarchy-ready hooks. Townhall MVP already shipped (T280-T288). T287 may be the only uncommitted piece. Small code task. | **UNBLOCK** → set pending, assign coder |
| T455 | blocked | SnapshotLinkRegistry admin panel. Depends on T438 (done). No real blocker. Web panel build. | **UNBLOCK** → set pending, assign coder |

---

## Recommended Execution Order

### Wave 1 (start immediately — no blockers)

**Parallel track A:** FAOSale Dashboard
- T373 (analyst) → T374 (analyst) → T375 (coder) → T376 (coder) → T377 (analyst)

**Parallel track B:** Proposal 22 Analysis
- T370 (analyst) → T371 (analyst) → T372 (analyst, human review)

**Quick wins:**
- T197 (coder) — Ownable2Step migration, small PR
- T287 (coder) — futarchy hooks commit
- T455 (coder) — SnapshotLinkRegistry admin panel
- T145 (analyst) — ERC-8004 research

### Wave 2 (after Wave 1 decisions land)

**Track C1:** Bonds Alignment (after T362 unblocked, informed by T370-T372 decisions)
- T362 (analyst) → T378 → T379 → T380 (coder) → T381

**Track C2:** TownHall Integration (can start immediately since T382 is done)
- T383 (analyst) → T384 (coder) → T385

### Wave 3 (when external blocker resolves)

Gated by T101 (needs resolved futarchy proposal on Gnosis):
- T470 → T471 → T472 → T473 → T474 → T475

### Backlog (defer until Waves 1-3 are progressing)

- T476, T477, T478 — speculative, too many layers of dependencies

---

## Tasks to Close (obsolete)

| Task | Reason |
|------|--------|
| T99 | Work completed as part of T100-T111 cycle. Phase 7 tests exist in repo. PR #7 merged. |

**Note:** Only 1 task is clearly obsolete. The others are either still relevant or need human confirmation.

---

## Tasks to Unblock (set pending + assign)

| Task | New status | Assignee | Rationale |
|------|-----------|----------|-----------|
| T145 | pending | analyst | Pure research, no real blocker. Was parked during stabilization. |
| T197 | pending | coder | Small code change, no external dependency. |
| T287 | pending | coder | Small commit task, TownHall MVP is done. |
| T362 | pending | analyst | Parent planner, FAOSale parent T361 is done. Can start planning. |
| T455 | pending | coder | Dependency T438 is done. Web panel build. |

---

## Tasks Needing Human Input

| Task | What's needed | From whom |
|------|--------------|-----------|
| T101 | Resolved futarchy proposal on Gnosis (CTF payoutDenominator > 0) | On-chain event / Kas |
| T372 | CEO sign-off on Proposal 22 recommendation | Kas |

---

## Dependency Graph (simplified)

```
Wave 1 (parallel):
  Epic A: T373 → T374 → T375 → T376 → T377
  Epic B: T370 → T371 → T372 (→ human review)
  Quick:  T197, T287, T455, T145

Wave 2 (after decisions):
  C1: T362 → T378 → T379 → T380 → T381
  C2: T383 → T384 → T385

Wave 3 (external gate):
  T101 (blocked: on-chain) → T470 → T471 → T472 → T473 → T474 → T475

Backlog:
  T476, T477, T478
```
