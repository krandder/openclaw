# T603 — META-8 QA, Launch, and Migration Program Plan

Date: 2026-02-26
Parent task: T603
Program: Futarchy Web Redo
Source: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## Objective

Migrate from existing surfaces to new subdomains with minimal disruption through controlled QA, rollout gates, and migration operations.

## Spawned Child Tasks

- **T723** — WEBREDO-M8-01: Cross-app E2E suite (wallet+data+tx)
- **T724** — WEBREDO-M8-02: Cross-browser matrix (Chrome/Safari/Firefox/mobile)
- **T725** — WEBREDO-M8-03: Staging environments per subdomain
- **T726** — WEBREDO-M8-04: Shadow traffic testing strategy
- **T727** — WEBREDO-M8-05: DNS/SSL setup for fao and markets
- **T728** — WEBREDO-M8-06: Cutover strategy app.futarchy.fi -> markets.futarchy.ai
- **T729** — WEBREDO-M8-07: Redirects + deprecation messaging plan
- **T730** — WEBREDO-M8-08: User migration guide + release notes
- **T731** — WEBREDO-M8-09: Launch readiness review framework
- **T732** — WEBREDO-M8-10: Phased rollout with monitoring gates
- **T733** — WEBREDO-M8-11: Post-launch bug bash + hotfix window
- **T734** — WEBREDO-M8-12: Retrospective + next-wave backlog

## Execution Waves

### Wave A — Validation foundation
- T723, T724, T725
- Goal: establish quality and environment baseline before migration actions.

### Wave B — Migration mechanics and cutover prep
- T726, T727, T728, T729, T730
- Goal: make traffic transition, DNS/certs, messaging, and user guidance rollout-ready.

### Wave C — Launch control and post-launch learning
- T731, T732, T733, T734
- Goal: enforce go/no-go rigor, phased rollout gating, and structured post-launch improvement.

## Guardrails

1. No production cutover without launch-readiness evidence and explicit go/no-go signoff.
2. Rollout must be phased with measurable gates and immediate rollback criteria.
3. User migration communication must be proactive, clear, and versioned.
4. Post-launch bug bash and retrospective are mandatory, not optional follow-ups.

## Completion Criteria for T603

T603 can move from review to done after:
- all child tasks T723–T734 are accepted,
- QA/staging/cutover artifacts are coherent and executable,
- launch gating + rollback controls are approved,
- and post-launch operations and next-wave backlog workflow are in place.
