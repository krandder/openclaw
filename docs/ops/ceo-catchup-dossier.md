# CEO catch-up dossier — Futarchy Labs

_Date:_ 2026-02-15 (UTC)

## Executive snapshot (what matters)
- **State:** Arbitration + Snapshot X execution-gating implementation is packaged as **FAO PR #7**.
- **Confidence:** Unit tests green; fork tests exist but **true E2E fork proof is gated** on having a *resolved* futarchy proposal on Gnosis (CTF `payoutDenominator(conditionId)` / decision condition id > 0).
- **Main risk:** integration confidence gap until we have a resolved onchain fixture.
- **Next 2–3 weeks:** land PR + make bootstrap/CI boring; run “real” fork E2E; add deploy/ops baseline.

## What shipped (artifacts)
- PR: https://github.com/futarchy-fi/FAO/pull/7
- High-level contents:
  - `FutarchyArbitration.sol`: escrow + flip-only bonding, timeout finalize, withdraw accounting
  - Queue/graduation + evaluation states; evaluator interface
  - `SXArbitrationExecutionStrategy`: gates Snapshot X `getProposalStatus` and `execute` on arbitration acceptance
  - Evaluators: `ManualEvaluator` (owner-controlled), `FutarchyEvaluator` (reads outcome from CTF payouts)
  - Unit tests + invariants + Gnosis fork tests (env-gated)

Supporting memos in repo docs:
- `docs/t112-snapshotx-upstream-and-wrapper-feasibility.md`
- `docs/t113-bonding-parameterization.md`
- `docs/t114-graduation-queue-game-theory.md`
- `docs/t115-payout-accounting-invariants-audit-checklist.md`
- `docs/t116-integration-roadmap-after-phase7.md`

## Proven vs not yet proven
**Proven (local/unit):**
- Arbitration accounting, flip semantics, idempotence, withdraw safety covered by unit tests/invariants.
- Snapshot X gating: `Space.execute()` blocked until arbitration accepts (in tests).

**Not yet proven (real-world fork):**
- Full E2E fork path that actually executes on a *resolved* futarchy outcome.
  - Current default probed proposal is unresolved (`payoutDenominator == 0`), so E2E tests early-return by design.

## CEO risk register (top 3)
1. **E2E confidence gap:** without a resolved real proposal fixture, we might discover mismatches late (IDs, status enums, payload encoding).
2. **Canonicality ambiguity:** “approved?” must be one thing across system boundaries (SnapshotX status vs arbitration acceptance vs bond winner).
3. **Operational readiness:** deploy scripts, address registry, and “what to do when stuck” runbooks aren’t yet packaged.

## Recommended focus (next 2–3 weeks)
### Milestone A — Land PR + make CI/bootstrap boring
- Ensure Actions green and a fresh clone builds (submodules/forge deps/OZ expectations).

### Milestone B — True fork E2E run (resolved fixture)
- Find (or deterministically create) a **resolved** futarchy proposal on Gnosis to use as fixture.
- Run fork tests with `RUN_GNOSIS_FORK_TESTS=true` and assert the actual `Space.execute()` path.

### Milestone C — Deployment + ops baseline
- Foundry deploy scripts + addresses registry.
- Minimal monitoring + runbooks (queue stuck, safety mode, evaluation stalled, upgrade/rollback).

## Metrics to track weekly (pragmatic)
**Shipping/quality**
- CI: % green runs on main + PRs; mean time to fix red.
- Time from PR opened → merged.

**Protocol readiness**
- # of fork E2E scenarios that pass without early-return.
- Median/95p time-to-finality for arbitration (bonding → evaluation → accepted/rejected) in tests/sims.

**Economic safety**
- Worst-case bond exposure given parameters (m/baseX/MAX_QUEUE/safety threshold S).
- # of invariant failures / accounting assertions triggered (should be 0).

## Open CEO decisions (needs a crisp stance)
1. **Canonical “approved/executable” boolean for downstream consumers**
   - Proposed convention: Snapshot X executability is the user-facing “approved/executable” *once vote accepted AND arbitration accepted*; arbitration acceptance is the gating predicate; bond payout is a consequence.
2. **Binding between SnapshotX proposal and arbitration ID**
   - Current direction: bind via `arbId = uint256(keccak256(executionPayload))` and **document invariants** (no payload change without ID change).

## Runway/priorities (placeholders to fill)
- **Runway:** not enough data in-repo to state cash/runway; capture a single number + burn in an internal CEO doc.
- **Top priorities until arbitration is merged + proved on fork:** (1) E2E fixture + fork proof, (2) bootstrap/CI reliability, (3) deploy/ops baseline.

---
_Appendix:_ `docs/futarchy-evaluator-integration.md` explains why CTF payouts were used as the outcome oracle (interfaces didn’t expose outcome directly).
