# T614 — Futarchy Web Redo Scope Freeze (v1 vs v1.1)

Date: 2026-03-01 UTC  
Parent: T595 (META-0)  
Source plan: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## Purpose
Freeze delivery boundaries to prevent scope creep during execution.

- **v1** = launch-safe, migration-critical scope.
- **v1.1** = first expansion wave after v1 stabilization.
- **Deferred** = intentionally excluded until a later planning cycle.

---

## Inputs used
- `/tmp/futarchy-web-redo-epic-meta-tasks.md`
- `docs/ops/futarchy-web-redo/meta0/subdomain-acceptance-criteria.md`
- `docs/ops/futarchy-web-redo/meta0/unresolved-issues-migration-backlog.md`
- `docs/ops/futarchy-web-redo/meta0/module-disposition-matrix.md`
- `docs/ops/futarchy-web-redo/meta0/current-route-map-and-journeys.md`
- `docs/ops/futarchy-web-redo/meta0/non-functional-requirements.md`
- `docs/ops/futarchy-web-redo/meta0/prod-dependency-inventory.md`
- `docs/ops/futarchy-web-redo/meta0/legal-risk-copy-requirements.md`

---

## Scope buckets

## MUST-HAVE (v1 freeze)

### 1) Core destination surfaces
- **`markets.futarchy.ai`**
  - Lean IA (list + detail + trade path)
  - Deterministic quote + slippage/min-received correctness
  - Correct closed/finalized/resolved behavior
- **`townhall.futarchy.ai`**
  - Proposal list + detail with lifecycle timeline
  - Cross-link into market execution where needed
  - Correct snapshot/deep-link behavior for proposal context
- **`fao.futarchy.ai`**
  - Production app shell (replace static stub)
  - Core participation path (wallet + quote + submit)
  - Treasury/status read visibility with freshness timestamps
- **`futarchy.ai`**
  - Canonical landing/router to Townhall/FAO/Markets
  - Destination state badges and stable handoff links

### 2) Migration-critical correctness carry-over
- `futarchy-web#20` unresolved launch-critical subset: **B, 14, 23, 26**
- `futarchy-web#64` invalid event probability behavior removal
- `futarchy-web#45` mobile fixes required for core completion flows
- `interface` correctness backlog equivalents for:
  - chain switching reliability
  - slippage/min-received consistency
  - finalized-state correctness
  - post-trade state integrity
  - snapshot/deep-link integrity

### 3) Shared platform + reliability gates
- Shared wallet connector + tx state machine baseline (META-1)
- Shared data adapter layer with fallback chain (checkpoint/subgraph/rpc) (META-1 + META-6)
- Stale-data signaling + health probes for critical data dependencies (META-6)
- Canary + rollback playbook execution per destination app before broad cutover (META-8)

### 4) Legal/risk baseline
- Required legal/risk copy at high-risk actions (trade/proposal/treasury)
- Eligibility/jurisdiction warnings active where required
- Legal copy versionable/configurable without architecture rework

---

## SHOULD-HAVE (target v1.1)

### 1) Product depth
- `futarchy-web#63` trade assist helper
- `futarchy-web#62` deeper non-custodial market UX rework beyond v1 baseline
- Townhall authoring depth (draft/publish flow hardening)
- FAO accessibility and richer interaction hardening beyond v1 minimum

### 2) UX quality tightening
- Chart quality refinements (axis stability, depth overlay polish)
- Broader mobile/tablet polish across destination apps
- Enhanced post-submit/post-trade confirmations

### 3) Ops/observability maturity
- Dependency-tagged SLO decomposition beyond aggregate health checks
- Deeper incident runbooks per subsystem

---

## DEFERRED (post-v1.1 unless severity reclassification)
- Broad i18n rollout beyond prepared hooks
- Advanced strategy/power-user tooling in Markets
- Deep analytics expansion beyond core conversion + failure funnels
- Large architecture rewrites without direct launch-risk reduction
- Non-critical backlog items not tied to migration-safe journey completion

---

## Dependency-aware sequencing notes

## S0 — Freeze prerequisites
- Finalize keep/replace/deprecate decisions
- Confirm ownership for wallet/data/deploy/infra boundaries
- Lock subdomain acceptance criteria and launch gates

## S1 — Shared foundation + data reliability (blocking)
- Ship shared wallet + tx machine + error taxonomy
- Ship shared data access + fallback order + stale-data warnings
- Confirm DNS/TLS/deploy lanes per subdomain

## S2 — Markets-first execution path
- Deliver Markets core route and trade path
- Validate quote/slippage/finalized-state correctness under realistic traffic

## S3 — Townhall + FAO core path on shared foundation
- Deliver Townhall lifecycle and cross-links
- Deliver FAO participation baseline using shared wallet/data

## S4 — Landing + cutover readiness
- Finalize `futarchy.ai` routing + migration messaging
- Execute canary and rollback drills per subdomain
- Pass cutover gates before broad traffic shift

### Freeze blockers (must be resolved before cutover)
- Unresolved chain-switch or quote/slippage correctness defects
- Unresolved stale-data/index freshness failures
- Missing proven rollback path
- Missing legal/risk gating on high-risk actions

---

## Signed-off assumptions (scope-freeze baseline)
These assumptions are **signed-off for execution planning** and stay in force unless reopened by reviewer decision.

- **A1 (signed-off):** No protocol/contract redesign in v1 or v1.1.
- **A2 (signed-off):** Migration focus is destination apps (`markets`, `townhall`, `fao`), not legacy surface expansion.
- **A3 (signed-off):** Data-plane reliability (freshness/fallback/probes) is mandatory before stability claims.
- **A4 (signed-off):** Legal/risk framework ships in v1; wording may iterate with counsel without scope reset.
- **A5 (signed-off):** v1.1 is depth/hardening, not architecture reset.
- **A6 (signed-off):** Any post-v1.1 structural rewrite requires separate RFC/ADR.

Sign-off authority for this freeze artifact:
- Reviewer: **hermes**
- Assignee: **analyst**
- Effective for planning: **yes** (until explicit reopen)

Re-open triggers:
- New legal/policy constraint
- New launch-blocking dependency discovered at code freeze
- Measured SLO risk requiring boundary shift

---

## Explicit out-of-scope list
The following are explicitly out-of-scope for **v1 and v1.1** unless separately approved:

- Full tokenomics/protocol redesign
- Multi-chain expansion beyond currently supported production pathways
- Enterprise/compliance programs beyond baseline user-risk warnings
- Non-essential campaign microsites/marketing tooling
- Experimental AI assistant features not tied to core migration journeys
- Broad “rewrite everything” initiatives without direct reliability impact

---

## v1 exit criteria
All must be true:
1. Every MUST-HAVE item is complete.
2. Subdomain acceptance criteria pass.
3. MVP NFR thresholds are met (or exception accepted with owner + deadline).
4. No open migration-critical blocker remains in carry-over scope.

Change control:
- Any new v1 item requires reviewer approval **and** equal displacement (no silent net scope growth).

---

## Acceptance evidence summary
- **Must-have / should-have / deferred buckets present:** Sections **“MUST-HAVE (v1 freeze)”**, **“SHOULD-HAVE (target v1.1)”**, **“DEFERRED (post-v1.1...)”**.
- **Dependency-aware sequencing notes present:** Section **“Dependency-aware sequencing notes”** with S0→S4 ordering and explicit freeze blockers.
- **Signed-off assumptions present:** Section **“Signed-off assumptions (scope-freeze baseline)”** with A1–A6 marked signed-off and reopen triggers.
- **Explicit out-of-scope list present:** Section **“Explicit out-of-scope list”**.
