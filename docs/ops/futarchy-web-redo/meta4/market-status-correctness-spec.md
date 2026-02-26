# WEBREDO-M4-12 — Market Status Correctness Spec

Date: 2026-02-26 UTC  
Task: T682  
Parent: T599 (META-4)

## Objective

Provide canonical rules for determining market status (open/finalized/resolved), source precedence, conflict resolution, and test fixtures for edge transitions so downstream surfaces never mislabel a market’s lifecycle state.

---

## 1) Status derivation model

- **Status candidates:** `open` (market accepting activity), `finalized` (market outcome locked but settlement pending), `resolved` (payouts delivered). Each state is derived from the canonical `MarketStatusRecord` with fields: `marketId`, `resolutionState`, `finalizationSignature`, `settlementTxHash`, `operatorOverride`, `sourceReferences[]`.
- **Derivation rules (ordered):**
  1. If `resolutionState` = `resolved` and `settlementTxHash` confirmed on-chain, status=resolved.
  2. Else if `finalizationSignature` present + `resolutionState` != `open`, status=finalized (awaiting payout or verification).
  3. Else if `operatorOverride.forceResolve` true + manual evidence verified, status=resolved with `overrideSource`.
  4. Otherwise, status=open. 
- Additional flags: `resolutionConfidence` (0–1) computed from source agreement, `finalizationAgeSec`, `consensusStatus` (match/mismatch) used for UI severity.

Statuses are recomputed every time a source updates; clients use `statusVersion` and `timestampUtc` to avoid flapping. Derivation is deterministic: same inputs → same status.

---

## 2) Source precedence & conflict resolution

- Precedence tiers (highest first):
  1. On-chain settlement events (confirmation) + indexer match.
  2. Snapshot verification with signed proof + oracle agreement.
  3. Operator manual overrides (must include auditRef + reason). 
- When multiple sources disagree:
  - If on-chain exists, follow it regardless of others unless evidence of reorg; log `status.conflict` and emit `discrepancySummary` explaining divergence.
  - If only snapshot vs oracle conflict, use highest `integrityScore` (0–1) and append `conflictBadge` (orange). Provide UI message: `Oracle reports outcome A, snapshot reports B.`
  - Operator overrides can only set status=resolved if `(reason + incidentId)` is provided; the override `sourceReference` is appended to the `sourceReferences` array and the conflict is elevated to `manualReview`. The UI shows `Override reason: ...`.
- `status.overrideLock` prevents automated reversion for `override-confirmed` status until next audit cycle. If subsequent sources disagree, emit `status.lockedConflict` and require operator explicit release.

---

## 3) Tests & fixtures for edge transitions

- Provide deterministic fixtures in `tests/fixtures/market-status`:
  1. `reorg-detected.json`: chain reports settlement tx, then revert; expected statuses: `finalized` then `open` with conflict warning.
  2. `snapshot-mismatch.json`: snapshot says `resolved` while oracle still `finalized`; expected `finalized` with `conflictBadge` and `auditRef` logged.
  3. `manual-override.json`: automation stuck, operator force-resolves; expected status=resolved locked by override until manual release.
  4. `indexer-delay.json`: finalization signature present but settlement missing -> status=finalized with `finalizationAgeSec` > threshold and `dataStale` warning.
- Tests assert `statusVersion` increments on each source update, `status.conflict` flagged when precedence applied, and UI-friendly `discrepancySummary` text generated.

---

## 4) Acceptance mapping

- **Canonical status derivation rules:** Section 1 enumerates ordered derivation logic, versioning, and flags.  
- **Source precedence/conflict resolution:** Section 2 defines tiers, override handling, locking rules, and conflict messages.  
- **Tests/fixtures:** Section 3 lists deterministic fixtures + expected outcomes for key edge cases.

---

## 5) Next steps

1. Implement status derivation in the `market-status` service with versioning metadata.  
2. Materialize the fixtures in `tests/fixtures/market-status` and run status transition checks in CI.  
3. Surface `conflictBadge`/`discrepancySummary` in the market list (T672) and resolution panel (T648) with links to the audit trail.
