# T614 — Futarchy Web Redo Scope Freeze (v1 vs v1.1)

Date: 2026-02-27 UTC  
Parent: T595 (META-0)  
Source plan: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## Purpose
Lock delivery boundaries so teams can execute without scope churn.

- **v1**: launch-safe baseline for migration from current surfaces.
- **v1.1**: first expansion wave after v1 launch stabilization.

---

## Inputs used for this freeze
- `/tmp/futarchy-web-redo-epic-meta-tasks.md`
- `docs/ops/futarchy-web-redo/meta0/subdomain-acceptance-criteria.md`
- `docs/ops/futarchy-web-redo/meta0/unresolved-issues-migration-backlog.md`
- `docs/ops/futarchy-web-redo/meta0/module-disposition-matrix.md`
- `docs/ops/futarchy-web-redo/meta0/current-route-map-and-journeys.md`
- `docs/ops/futarchy-web-redo/meta0/non-functional-requirements.md`
- `docs/ops/futarchy-web-redo/meta0/prod-dependency-inventory.md`

---

## Scope buckets

## MUST-HAVE (v1 freeze)

### 1) Product surfaces (minimum viable cutover)
- `markets.futarchy.ai`
  - lean IA: market list + market detail + trade path
  - deterministic quote + slippage/min-received correctness
  - finalized/closed-market correctness (including invalid probability display removal)
- `townhall.futarchy.ai`
  - proposal list + proposal detail lifecycle visibility
  - links to market execution context
- `fao.futarchy.ai`
  - wallet connect + quote + submit transaction baseline
  - treasury/status read visibility required for safe participation
- `futarchy.ai`
  - landing/router with reliable links and destination state badges

### 2) Carry-over correctness backlog required in v1
- `futarchy-web#20` unresolved migration-critical set: **B, 14, 23, 26**
- `futarchy-web#64` remove invalid event probability display behavior
- `futarchy-web#45` critical mobile fixes for core completion flows
- `interface` correctness cluster equivalents for:
  - chain switching reliability
  - slippage/min-received consistency
  - finalized-state display correctness
  - post-trade UX state integrity
  - snapshot/deep-link correctness where user decision integrity depends on it

### 3) Shared platform + reliability requirements for v1
- Shared wallet connector + tx orchestration baseline (META-1)
- Shared data adapters for checkpoint/subgraph/rpc with fallback order defined (META-1 + META-6)
- Health probes and stale-data signaling active for registry/candles/indexing (META-6)
- Canary + rollback playbook per subdomain executed at least once (META-8)

### 4) Compliance/risk minimum for v1
- Required legal/risk copy shown at high-risk actions (trade/proposal/treasury paths)
- Jurisdiction/eligibility warning gates active where required
- Legal copy is versionable/configurable without architecture rewrite

---

## SHOULD-HAVE (target v1.1)

### 1) Product depth
- `futarchy-web#63` trade assist helper
- `futarchy-web#62` deeper non-custodial market UX rework beyond v1 baseline
- Townhall authoring depth (draft/publish role-aware flow hardening)
- FAO accessibility and interaction hardening beyond v1 baseline

### 2) UX and quality hardening
- chart quality refinements (axis jitter, depth overlay polish)
- broader mobile/tablet UX polish across all destination apps
- improved post-trade and post-submit confirmations

### 3) Observability and operations
- dependency-tagged SLO decomposition (beyond aggregate watchdog health)
- stronger runbook depth and incident response templates per subsystem

---

## DEFERRED (post-v1.1 unless severity is reclassified)
- broad i18n rollout beyond prepared hooks
- advanced strategy tooling in markets (assistive power-user features)
- deep analytics expansion beyond core conversion + failure funnels
- large architecture rewrites without direct launch-risk reduction
- non-critical backlog items not mapped to migration-critical journey completion

---

## Dependency-aware sequencing (freeze order)

## S0 — Freeze prerequisites (must complete before app-by-app build commitments)
- Confirm keep/replace/deprecate decisions from module matrix
- Confirm owner + backup owner for wallets/data/deploy/infrastructure boundaries
- Lock acceptance criteria per subdomain

## S1 — Shared foundation + data reliability (must precede feature-complete app claims)
- Build shared wallet + tx state machine + error taxonomy
- Build shared data access layer + fallback chain + stale-data warnings
- Establish DNS/TLS/deploy lane per subdomain

## S2 — Markets-first execution path
- Deliver `markets` core path and migration-critical correctness fixes
- Validate quote/slippage/finalized-state correctness under realistic traffic

## S3 — Townhall + FAO core delivery
- Townhall lifecycle views + cross-links to markets
- FAO participation baseline using shared wallet/data foundations

## S4 — Landing + cutover + rollback readiness
- finalize `futarchy.ai` routing and migration messaging
- execute canary and rollback drills per subdomain
- pass cutover gates before broad traffic shift

### Freeze blockers (cannot proceed to cutover)
- unresolved chain-switch or quote/slippage correctness defects
- unresolved stale-data / index freshness failures
- no proven rollback path
- unresolved legal/risk gating gaps on high-risk actions

---

## v1 exit criteria (enforcement)
All must be true:
1. Every MUST-HAVE item is complete.
2. Global + per-subdomain acceptance criteria pass.
3. MVP NFR thresholds are met (or time-bounded exception approved).
4. No open Critical migration blocker remains in carry-over set.

Change-control rule:
- Any new v1 item requires reviewer approval **and** displacement of an existing in-scope v1 item (no net scope growth).

---

## Signed-off assumptions (for reviewer confirmation)
Status defaults to `pending` until reviewer confirmation.

- **A1 (pending):** No contract-system rewrite in v1 or v1.1.
- **A2 (pending):** Migration focus is destination apps (`markets`, `townhall`, `fao`), not expansion of legacy surfaces.
- **A3 (pending):** Data-plane reliability (freshness/fallback/probes) is mandatory before declaring stability.
- **A4 (pending):** Legal/risk copy framework ships in v1 even if wording iterates with counsel.
- **A5 (pending):** v1.1 is for depth/hardening, not architecture reset.
- **A6 (pending):** Any post-v1.1 structural rewrite requires separate RFC/ADR and is out of this freeze.

Reviewer sign-off block:
- Reviewer: `hermes`
- Decision: `accept` / `revise`
- Date: `____-__-__`
- Notes: `____________________________`

---

## Explicit out-of-scope list (v1 and v1.1)
- full tokenomics or protocol redesign
- multi-chain expansion beyond currently supported production pathways
- enterprise/compliance programs beyond baseline user-risk warnings
- non-essential campaign microsites/marketing tooling
- experimental assistant/AI features not tied to core journey completion
- “nice-to-have” backlog not mapped to reliability, migration safety, or user completion

---

## Freeze summary
- **v1:** reliability-first, migration-safe, legally-gated core surfaces.
- **v1.1:** targeted depth and hardening without reopening foundation decisions.
- **Anything else:** deferred unless severity or launch risk forces reclassification.
