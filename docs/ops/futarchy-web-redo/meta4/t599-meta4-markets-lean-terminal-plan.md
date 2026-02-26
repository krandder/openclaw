# T599 — META-4 Markets Redo (`markets.futarchy.ai`) Plan

Date: 2026-02-26
Parent task: T599
Program: Futarchy Web Redo
Source: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## Objective

Deliver a full lean re-do of `app.futarchy.fi` focused on speed, clarity, and non-custodial trading correctness.

## Spawned Child Tasks

- **T671** — WEBREDO-M4-01: Lean IA for markets list/detail/positions
- **T672** — WEBREDO-M4-02: Market list with liquidity/volume/age sorting
- **T673** — WEBREDO-M4-03: Market detail YES/NO + spot panels
- **T674** — WEBREDO-M4-04: High-performance chart stack integration
- **T675** — WEBREDO-M4-05: Deterministic quote engine spec (buy/sell/split/merge/redeem)
- **T676** — WEBREDO-M4-06: Precise slippage + min-received display
- **T677** — WEBREDO-M4-07: Pre-trade simulation + post-trade reconciliation
- **T678** — WEBREDO-M4-08: Non-custodial transaction flow E2E
- **T679** — WEBREDO-M4-09: Approvals state machine (dedupe/redundancy prevention)
- **T680** — WEBREDO-M4-10: Safe app compatibility + Safe-aware UX
- **T681** — WEBREDO-M4-11: Chain/RPC failover and retry strategy
- **T682** — WEBREDO-M4-12: Market status correctness (open/finalized/resolved)
- **T683** — WEBREDO-M4-13: Closed-market behavior redesign
- **T684** — WEBREDO-M4-14: Trade history + position PnL views
- **T685** — WEBREDO-M4-15: Liquidity management actions + guardrails
- **T686** — WEBREDO-M4-16: Advanced order helpers (assistive hints)
- **T687** — WEBREDO-M4-17: Latency budget + skeleton loading strategy
- **T688** — WEBREDO-M4-18: Chart correctness fixes (axis stability + spot jitter)
- **T689** — WEBREDO-M4-19: Mobile/tablet adaptation for markets terminal
- **T690** — WEBREDO-M4-20: Production hardening + kill-switch controls

## Execution Waves

### Wave A — Core trading architecture
- T671, T673, T675, T678, T679
- Goal: lock IA and deterministic transaction/quote core before peripheral features.

### Wave B — Pricing/chart/data correctness
- T672, T674, T676, T677, T681, T682, T688
- Goal: guarantee correctness and performance of data-heavy interactions.

### Wave C — Product depth and risk controls
- T683, T684, T685, T686, T680
- Goal: improve decision surfaces, liquidity controls, helpers, and Safe compatibility.

### Wave D — Performance, adaptation, and release safety
- T687, T689, T690
- Goal: enforce latency budgets, mobile/tablet quality, and kill-switch hardening for production.

## Guardrails

1. Non-custodial correctness and transaction safety are release blockers.
2. Quote/slippage/simulation outputs must be deterministic and auditable.
3. Closed/finalized markets must never show misleading probability/trading affordances.
4. Launch readiness requires kill-switch controls, rollback paths, and explicit pass/fail gates.

## Completion Criteria for T599

T599 can move from review to done after:
- all child tasks T671–T690 are accepted,
- deterministic quote+tx+status contracts are coherent,
- chart/data correctness and latency targets are validated,
- production hardening and kill-switch controls are approved.
