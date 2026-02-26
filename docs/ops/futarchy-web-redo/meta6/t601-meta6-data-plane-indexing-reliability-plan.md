# T601 — META-6 Data Plane & Indexing Reliability Plan

Date: 2026-02-26
Parent task: T601
Program: Futarchy Web Redo
Source: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## Objective

Ensure charts and proposal data are deterministic, fast, and recoverable across the full data plane.

## Spawned Child Tasks

- **T701** — WEBREDO-M6-01: Unify endpoint contract across charts/subgraph/checkpoint
- **T702** — WEBREDO-M6-02: Canonical IDs + chain-prefix adapter
- **T703** — WEBREDO-M6-03: Health probes for registry and candles services
- **T704** — WEBREDO-M6-04: Stale-data detection + UI warnings
- **T705** — WEBREDO-M6-05: Fallback provider chain (checkpoint->subgraph->rpc)
- **T706** — WEBREDO-M6-06: Candle normalization for chart consistency
- **T707** — WEBREDO-M6-07: Data QA checks for pool classification
- **T708** — WEBREDO-M6-08: Backfill and replay scripts for indexing gaps
- **T709** — WEBREDO-M6-09: Data versioning + schema migration policy
- **T710** — WEBREDO-M6-10: Synthetic tests with known proposal fixtures
- **T711** — WEBREDO-M6-11: Per-chain latency/error dashboards
- **T712** — WEBREDO-M6-12: On-call runbook for indexer incidents

## Execution Waves

### Wave A — Contract and identity foundation
- T701, T702, T709
- Goal: lock canonical contracts, IDs, and evolution policy first.

### Wave B — Reliability controls and recovery paths
- T703, T704, T705, T706, T708
- Goal: enforce health detection, fallbacks, normalization, and replay recovery.

### Wave C — Quality gates and operations
- T707, T710, T711, T712
- Goal: QA rigor, synthetic regression gates, observability dashboards, and incident runbooks.

## Guardrails

1. Determinism and recoverability are required before performance tuning.
2. Fallback chains must be bounded and observable; no silent indefinite retries.
3. Stale data must always be visible to users/operators with clear severity.
4. Replay/backfill workflows must be idempotent and rollback-safe.

## Completion Criteria for T601

T601 can move from review to done after:
- all child tasks T701–T712 are accepted,
- endpoint/ID/versioning contracts are coherent,
- health/fallback/staleness policies are testable and implemented-ready,
- and dashboard + runbook coverage supports operational ownership.
