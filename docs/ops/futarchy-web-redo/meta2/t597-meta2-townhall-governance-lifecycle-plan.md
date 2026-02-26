# T597 — META-2 Townhall Product (Governance Lifecycle) Plan

Date: 2026-02-26
Parent task: T597
Program: Futarchy Web Redo
Source: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## Objective

Make `townhall.futarchy.ai` the full governance operating surface, with deterministic lifecycle UX and operational controls.

## Spawned Child Tasks

- **T639** — WEBREDO-M2-01: Townhall IA + navigation tree
- **T640** — WEBREDO-M2-02: Proposal creation wizard (validation + preview)
- **T641** — WEBREDO-M2-03: Draft/publish flow with role checks
- **T642** — WEBREDO-M2-04: Snapshot linking + verification flow
- **T643** — WEBREDO-M2-05: Proposal listing (filter/sort/search)
- **T644** — WEBREDO-M2-06: Proposal detail lifecycle timeline
- **T645** — WEBREDO-M2-07: Bond/bid placement UX with simulation
- **T646** — WEBREDO-M2-08: Active evaluation dashboard spec
- **T647** — WEBREDO-M2-09: Oracle/evaluation status panel (TWAP + pipeline)
- **T648** — WEBREDO-M2-10: Resolution outcomes panel + audit trail
- **T649** — WEBREDO-M2-11: Participant positions and exposure panel
- **T650** — WEBREDO-M2-12: Governance notifications system spec
- **T651** — WEBREDO-M2-13: Admin controls (retries/rebindings)
- **T652** — WEBREDO-M2-14: Backoffice handoff views
- **T653** — WEBREDO-M2-15: Cross-linking to Markets terminal
- **T654** — WEBREDO-M2-16: Cross-linking to FAO treasury context
- **T655** — WEBREDO-M2-17: Mobile UX hardening for core governance flows
- **T656** — WEBREDO-M2-18: E2E scenario suite (create->evaluate->resolve)

## Execution Waves

### Wave A — Structure and lifecycle baseline
- T639, T641, T642, T644
- Goal: lock IA, role transitions, verification, and lifecycle timeline contracts.

### Wave B — Core user workflows
- T640, T643, T645, T646, T647, T648, T649
- Goal: define end-user and operator-visible governance workflows.

### Wave C — Operations and ecosystem integration
- T650, T651, T652, T653, T654
- Goal: notifications, controls, backoffice handoff, and cross-surface navigation.

### Wave D — Quality and readiness gates
- T655, T656
- Goal: mobile hardening and deterministic end-to-end verification.

## Dependency Notes

- Task metadata indicates scheduler gating based on dependencies (including T599). This META task still performs decomposition and planning.
- Execution ordering should prefer completion of META-1 contracts (shared platform foundation) before implementation-heavy Townhall delivery.

## Guardrails

1. Every child spec must include failure/recovery states, not only happy paths.
2. Governance actions with side effects require explicit role checks and audit trail requirements.
3. Cross-linking must preserve intent context and degrade safely if destination is unavailable.
4. Mobile and E2E readiness are release gates, not optional polish.

## Completion Criteria for T597

T597 can move from review to done after:
- all child tasks T639–T656 are accepted,
- lifecycle-critical specs (role flow, timeline, oracle/status, outcomes) are consistent,
- integration contracts to Markets/FAO are explicit and testable,
- and unresolved scope gaps are tracked as follow-up tasks.
