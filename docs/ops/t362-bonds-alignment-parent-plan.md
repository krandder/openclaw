# T362 — Bonds Alignment with FutarchyArbitrator: Parent Plan

Date: 2026-02-23 (UTC)
Task: T362 (parent planner)
Depends on: T370-T372 (Proposal 22 analysis — done), T382 (TownHall inventory — done)

---

## 1. Objective

Migrate Proposal 22 bonds from legacy flat-file format (`bonds.json` with `side`/`amount`/`actor` fields) to the canonical `bond.v1` schema keyed by `arbId`, aligned with FutarchyArbitration.sol's on-chain bond model. The result: a single bond representation used by both the TownHall API layer and future on-chain settlement paths.

## 2. Current State Assessment

### 2.1 What exists and is done

| Artifact | Task | Status | Location |
|----------|------|--------|----------|
| Bond data path inventory | T378 (doc) | **Design doc done**, task still `pending` | `docs/ops/t362-bonds-alignment-inventory.md` |
| Canonical bond.v1 schema + mapping rules | T379 (doc) | **Design doc done**, task still `pending` | `docs/ops/t379-bond-schema-mapping.md` |
| Migration script + tests | T380 (code) | **Implemented in archive**, task still `pending` | `.archive/scripts/townhall_bond_migrate.py`, `.archive/scripts/townhall_bond_schema.py`, `.archive/scripts/tests/test_townhall_bond_migration.py` |
| Canonical output artifact | T380 (data) | **Generated** | `.archive/data/townhall-mvp/bonds.canonical.json` |
| Verification runbook | T381 (doc) | **Written**, task still `pending` | `docs/ops/t381-bonds-alignment-verification-runbook.md` |
| Bonds-in-proposals design | T383 (doc) | **Design doc done**, task still `pending` | `docs/ops/t383-bonds-in-proposals-design-mapping.md` |
| Implementation patch draft | T384 (doc) | **Patch draft written**, task still `pending` | `docs/ops/t384-townhall-bonds-in-proposals-patch-draft.md` |
| TownHall verification runbook | T385 (doc) | **Written**, task still `pending` | `docs/ops/t385-townhall-fork-connect-verification-runbook.md` |
| arb-id-map.v1 | — | **Created** (6 entries, Proposal 22 mapped) | `.archive/data/townhall-mvp/arb-id-map.json` |
| Proposal 22 current-state analysis | T370 | **Done** | `docs/ops/proposal22-current-state.md` |
| Proposal 22 alternatives scorecard | T371 | **Done** | `docs/ops/proposal22-alternatives-scorecard.md` |
| Proposal 22 recommendation + phased plan | T372 | **Done** | `docs/ops/proposal22-recommendation-phased-plan.md` |

### 2.2 What is NOT done

1. **Task statuses are stale**: T378-T381 and T383-T385 all show `pending` despite having completed deliverables. They were never formally marked `review`/`done`.

2. **Migration code lives in `.archive/`**: The scripts (`townhall_bond_schema.py`, `townhall_bond_migrate.py`) and data (`bonds.canonical.json`) are in the archive directory. They haven't been promoted to the live `scripts/` path (which is empty — TownHall MVP server also in `.archive/`).

3. **T384 patch not applied**: The `townhall_bonds_in_proposals` patch (bonds embedded in proposals, API gating) exists as a design diff but has never been applied to `townhall_mvp_server.py` or `townhall_proposal_schema.py`.

4. **No on-chain integration**: The canonical `bond.v1` schema maps cleanly to FutarchyArbitration.sol's `arbId`/`yesBond`/`noBond` model, but no adapter reads from on-chain state. Current `sourceMode` is always `mock-file`. On-chain reading is blocked by T101 (needs resolved futarchy proposal on Gnosis).

5. **No E2E verification run**: The T381 and T385 runbooks define verification procedures, but neither has been executed with evidence captured.

### 2.3 Proposal 22 bond specifics

- **Legacy format**: 2 bonds in `bonds.json` — `{proposalId:22, side:"for", amount:"300", actor:"demo:alice"}` and `{proposalId:22, side:"against", amount:"120", actor:"demo:bob"}`
- **Canonical format**: Maps to `{arbId:"22", lane:"yes", amountWei:"300", sourceMode:"mock-file"}` and `{arbId:"22", lane:"no", amountWei:"120", sourceMode:"mock-file"}`
- **arb-id-map**: `proposalId:22 → arbId:22` (identity mapping for demo — real deployments may diverge)
- **Proposal state**: `closed`, `unsettled`, `futarchy-ready`
- **Net signal**: +180 (FOR winning)

## 3. Gap Analysis

### Gap 1: Stale task statuses (administrative)
Child tasks T378, T379, T381, T383, T385 have completed deliverables but were never marked `review`/`done`. The task graph shows false blockers.

**Action**: Close stale design tasks that have verified output artifacts.

### Gap 2: Migration code not in production path
Scripts and canonical output are in `.archive/`. The live `scripts/` directory has no TownHall code at all.

**Action**: This is an architectural decision — either promote `.archive/` to live, or keep everything in `.archive/` until TownHall is re-deployed. For now, the archive location is acceptable since TownHall MVP server itself is archived.

### Gap 3: T384 patch unapplied
The bonds-in-proposals patch exists as a diff spec but was never applied to the server code.

**Action**: Apply the patch to the archived server code, run the defined tests, capture evidence.

### Gap 4: No on-chain bond adapter
`sourceMode=onchain` path doesn't exist yet. Reading from FutarchyArbitration.sol on Gnosis is blocked by T101.

**Action**: This is explicitly out of scope for the current migration. The canonical schema supports `sourceMode=onchain` by design — the adapter will be built when the external dependency resolves (T101 → T470 chain).

### Gap 5: No E2E verification evidence
Runbooks exist but haven't been executed.

**Action**: Execute verification procedures against archived server + migrated data.

## 4. Migration Plan

### Phase 1: Administrative cleanup (analyst, immediate)
1. Mark T378 as `review` — inventory doc exists at `docs/ops/t362-bonds-alignment-inventory.md`
2. Mark T379 as `review` — schema doc exists at `docs/ops/t379-bond-schema-mapping.md`
3. Mark T383 as `review` — design doc exists at `docs/ops/t383-bonds-in-proposals-design-mapping.md`

### Phase 2: Apply and verify migration code (coder, ~1 session)
**T380 — Implement adapter changes + migration script**
- Code already exists in `.archive/scripts/`. Verify it runs correctly:
  1. Run unit tests: `python3 -m unittest -q .archive/scripts/tests/test_townhall_bond_migration.py`
  2. Run dry-run migration: `python3 .archive/scripts/townhall_bond_migrate.py --in .archive/data/townhall-mvp/bonds.json --arb-map .archive/data/townhall-mvp/arb-id-map.json --dry-run`
  3. Verify canonical output checksums match T381 runbook expectations
  4. Apply T384 patch (bonds-in-proposals) to archived server code
  5. Run smoke tests per T385 verification checklist
- Mark T380 as `review` with test evidence

### Phase 3: Verification and evidence capture (analyst, ~1 session)
**T381 — Bonds alignment verification**
- Execute the T381 runbook step-by-step against `.archive/` code+data
- Capture checksums, dry-run output, and test results
- Mark T381 as `review` with evidence artifact

**T385 — TownHall fork/connect verification**
- Execute verification checklist from T385 (if server can be brought up from archive)
- If server cannot boot (missing deps/config), document the gap and mark T385 blocked with specific ask
- Mark T385 as `review` with evidence or block with clear dependency

### Phase 4: TownHall patch implementation (coder, ~1 session)
**T384 — Implementation plan + patch draft**
- Apply the unified diff from T384 doc to `.archive/scripts/townhall_mvp_server.py` and `townhall_proposal_schema.py`
- Add test file `test_townhall_bonds_projection.py` per the draft spec
- Run all tests
- Mark T384 as `review`

### Phase 5 (future, out of scope): On-chain adapter
When T101 unblocks (resolved futarchy proposal on Gnosis):
- Build `sourceMode=onchain` adapter that reads FutarchyArbitration.sol bond state via RPC
- Replace `mock-file` bonds with on-chain truth for Proposal 22
- This is tracked by the T470→T471→T472→T473 chain

## 5. Execution Order and Dependencies

```
Phase 1 (immediate, analyst — this task):
  Close stale design tasks: T378, T379, T383

Phase 2 (coder, no blockers):
  T380: verify migration code + apply T384 patch
    └── depends on: T379 schema (done), T384 patch spec (done)

Phase 3 (analyst, after Phase 2):
  T381: execute verification runbook with evidence
  T385: execute TownHall verification checklist
    └── depends on: T380 code applied + tests passing

Phase 4 (coder, parallel with Phase 3):
  T384: apply patch to server, add projection tests
    └── depends on: T383 design (done)

Phase 5 (future, gated by T101):
  On-chain bond adapter (new task when T101 resolves)
```

## 6. Risks and Mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| Archive server can't boot (missing deps) | Phase 3/4 blocked | Document missing deps; verify scripts can run standalone without full server |
| arb-id-map identity mapping (22→22) is coincidental | Wrong arbId in production | Map is explicit and auditable; real deployment must verify mapping against on-chain state |
| Canonical output drifts from on-chain truth | Data inconsistency | `sourceMode=mock-file` tag makes this explicit; on-chain adapter (Phase 5) is the fix |
| Patch draft may not apply cleanly to current server code | Implementation delay | Patch is well-specified; coder can adapt to current code state |

## 7. Success Criteria for T362

1. Parent plan document written (this file)
2. Stale child task statuses corrected (T378, T379, T383 marked for review)
3. Remaining work scoped into clear, executable phases with owners
4. No ambiguity about what's done vs. what remains
5. On-chain gap explicitly documented as future Phase 5 (out of scope, gated by T101)

## 8. Child Task Summary

| Task | Phase | Owner | Status | What remains |
|------|-------|-------|--------|-------------|
| T378 | 1 | analyst | deliverable exists, needs status update | Mark review |
| T379 | 1 | analyst | deliverable exists, needs status update | Mark review |
| T380 | 2 | coder | code exists in archive, needs verification | Run tests, apply T384 patch, capture evidence |
| T381 | 3 | analyst | runbook exists, needs execution | Execute runbook with evidence |
| T383 | 1 | analyst | deliverable exists, needs status update | Mark review |
| T384 | 4 | coder | patch spec exists, needs application | Apply diff, add tests, verify |
| T385 | 3 | analyst | runbook exists, needs execution | Execute checklist with evidence |
