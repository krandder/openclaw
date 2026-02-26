# T595 — META-0 Discovery, Baseline, and Scope Freeze Plan

Date: 2026-02-26
Parent task: T595
Program: Futarchy Web Redo
Source: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## Objective

Lock current-state inventory and freeze carry-over vs rewrite scope for v1/v1.1.

## Spawned Child Tasks

- **T604** — WEBREDO-M0-01: Audit repos + ownership map (assignee: analyst)
- **T605** — WEBREDO-M0-02: Inventory live production dependencies (assignee: analyst)
- **T606** — WEBREDO-M0-03: Route map + user journeys from app.futarchy.fi (assignee: analyst)
- **T607** — WEBREDO-M0-04: Wallet/transaction flow map + failure points (assignee: coder)
- **T608** — WEBREDO-M0-05: Import unresolved issue backlog for migration (assignee: analyst)
- **T609** — WEBREDO-M0-06: Duplicate logic map (interface vs futarchy-web) (assignee: coder)
- **T610** — WEBREDO-M0-07: Keep/replace/deprecate matrix by module (assignee: analyst)
- **T611** — WEBREDO-M0-08: Acceptance criteria per subdomain (assignee: analyst)
- **T612** — WEBREDO-M0-09: Non-functional requirements baseline (assignee: analyst)
- **T613** — WEBREDO-M0-10: Legal/risk copy and disclaimer requirements (assignee: analyst)
- **T614** — WEBREDO-M0-11: Scope freeze for v1 and v1.1 (assignee: analyst)
- **T615** — WEBREDO-M0-12: ADR set for discovery and scope freeze (assignee: analyst)

## Execution Sequence

### Wave A — Discovery Baseline (parallel)
- T604, T605, T606, T607, T608, T609

### Wave B — Decision Matrices and Quality Gates
- T610, T611, T612, T613
- Inputs: outputs from Wave A

### Wave C — Scope Lock + ADR
- T614, T615
- Inputs: outputs from Wave A + Wave B

## Guardrails

1. No assumptions without references to current repo/code/domain behavior.
2. Every child output must include unknowns, risks, and validation method.
3. Scope freeze (T614) must explicitly separate v1 from v1.1 and list out-of-scope items.
4. ADRs (T615) must include rollback/exit criteria.

## Completion Criteria for T595

T595 can move from review to done after:
- all child tasks T604–T615 are accepted,
- scope freeze document (T614) is approved,
- ADR index (T615) is approved,
- and unresolved blockers are converted into explicit follow-up tasks.
