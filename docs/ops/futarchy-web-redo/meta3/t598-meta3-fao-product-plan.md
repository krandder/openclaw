# T598 — META-3 FAO Product (`fao.futarchy.ai`) Plan

Date: 2026-02-26
Parent task: T598
Program: Futarchy Web Redo
Source: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## Objective

Deliver a production-grade FAO portal for sale, holdings, ragequit/exit flows, and transparency-first operations.

## Spawned Child Tasks

- **T657** — WEBREDO-M3-01: Migrate FAO from static stub to production Next app
- **T658** — WEBREDO-M3-02: Live contract reads/writes for sale and holdings
- **T659** — WEBREDO-M3-03: Accurate quoter panel (buy/sell/ragequit) with safeguards
- **T660** — WEBREDO-M3-04: Treasury panel with real-time metrics + source timestamps
- **T661** — WEBREDO-M3-05: Tx confirmation UX and post-confirmation states
- **T662** — WEBREDO-M3-06: Wallet UX for chain mismatch/allowance/signature flows
- **T663** — WEBREDO-M3-07: Historical activity feed from indexed data
- **T664** — WEBREDO-M3-08: Token distribution and vesting displays
- **T665** — WEBREDO-M3-09: Risk banners + parameter-change disclosure module
- **T666** — WEBREDO-M3-10: System status panel (subgraph/rpc/dependency health)
- **T667** — WEBREDO-M3-11: Mobile-first redesign for conversion and clarity
- **T668** — WEBREDO-M3-12: Accessibility pass (keyboard/screen reader/contrast)
- **T669** — WEBREDO-M3-13: i18n + number/currency formatting strategy
- **T670** — WEBREDO-M3-14: Production QA + canary release + rollback playbook

## Execution Waves

### Wave A — Core product foundation
- T657, T658, T659, T662
- Goal: lock app structure, contract integration, quoting safeguards, and wallet prerequisites.

### Wave B — Transparency and operational surfaces
- T660, T663, T664, T665, T666
- Goal: expose treasury/activity/disclosure/health with data integrity and provenance.

### Wave C — UX quality and release readiness
- T661, T667, T668, T669, T670
- Goal: deterministic transaction UX, mobile + accessibility quality, localization strategy, and launch/rollback readiness.

## Guardrails

1. User safety and transparency outrank visual polish in every flow.
2. Financial values must include provenance/freshness and deterministic formatting.
3. Every transaction path must define failure handling and post-confirmation reconciliation.
4. Launch readiness requires canary + rollback playbook and explicit pass/fail gates.

## Completion Criteria for T598

T598 can move from review to done after:
- all child tasks T657–T670 are accepted,
- contract/quote/wallet flows are consistent and testable,
- transparency modules (treasury/activity/risk/system status) are coherently specified,
- and release readiness assets (QA/canary/rollback) are approved.
