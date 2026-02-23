# T362 / T378 — Proposal 22 Bond Data Path Inventory (current state)

Date: 2026-02-18 (UTC)

## Scope
Inventory where Proposal 22 bond metadata currently lives across contracts, scripts, docs, and dashboard adapters, and separate canonical paths from legacy/mock paths.

## Canonical (target for alignment)
1. **On-chain arbitration state (authoritative)**
   - `src/FutarchyArbitration.sol`
   - Key identifiers/fields: `arbId`, proposal `state`, `yesBond`, `noBond`, `payoutConditionIdOf`, evaluator-driven settlement (`isAccepted` / `isSettled`).
2. **Evaluation/payout lane coupling**
   - `src/FutarchyEvaluator.sol`
   - Reads arbitration mapping `payoutConditionIdOf(proposalId)` and resolves winner side via CTF payout vector in futarchy mode.
3. **ID semantics / lane separation docs**
   - `docs/id-mapping-canonical.md`
   - `docs/arbitration-glossary.md`
   - Canonical naming: `arbId` (decision id alias), `payoutConditionId`, `bondWinnerSide`.

## Legacy / transitional / mock-file paths (non-canonical for Proposal 22)
1. **Townhall MVP file store**
   - `scripts/townhall_adapter.py` (`proposals.json`, `bonds.json`, `activity.jsonl`)
   - `scripts/townhall_mvp_server.py` APIs over local JSON rows.
2. **Schema normalizers and tests for file-based bonds**
   - `scripts/townhall_bond_schema.py`, `scripts/townhall_proposal_schema.py`
   - `scripts/tests/test_townhall_*`
3. **Integration planning docs referencing mock data files**
   - `docs/snapshot-codebase-integration-masterplan.md` (mentions `data/townhall-mvp/proposals.json` + `bonds.json`).

## Current mismatch summary
- Proposal 22 alignment should use **on-chain arbitration/evaluator schema**.
- Existing Townhall MVP bond JSON (`bonds.json`) is useful for local demo/UI but is **not canonical** for Proposal 22 production truth.
- Mapping work needed: adapter/view layer must consume canonical arbitration identifiers and normalize historical/mock rows into the same shape when needed.

## Inputs for next task (T379)
- Define single canonical bond payload shape keyed by `arbId` with explicit lane fields.
- Add deterministic mapping table from legacy Townhall fields (`proposalId`, `side`, `amount`, `actor`, timestamps) to canonical arbitration bond representation.
- Mark mock-file rows with `sourceMode=mock-file` to avoid mixing provenance with on-chain truth.
