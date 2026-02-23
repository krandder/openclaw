# T381 — Bonds alignment verification + rollback runbook

## Objective
Verify the canonical bond migration path is reproducible and safe to operate, then document rollback steps.

## Preconditions
- Legacy source exists: `data/townhall-mvp/bonds.json`
- Mapping source exists: `data/townhall-mvp/arb-id-map.json`
- Migration tool exists: `scripts/townhall_bond_migrate.py`
- Canonical schema helper exists: `scripts/townhall_bond_schema.py`

## Verification steps (deterministic)
1. Check artifact presence + checksum
   - `data/townhall-mvp/bonds.json` sha256: `5fc3be9ce5fd62f327c9c693d2645b4d998cc5ecba7ccf7c022a87f38b09fbfe`
   - `data/townhall-mvp/arb-id-map.json` sha256: `400c79cb24f805bac1ac05254011effe05758415ca564ec0f92d61296e23f897`
   - `data/townhall-mvp/bonds.canonical.json` sha256: `a3b7c753b0b8a193013b8cc8afca35a5d5645578a94d24ec78c72ea9b90175d4`
2. Dry-run migration against legacy input:
   - `python3 scripts/townhall_bond_migrate.py --in data/townhall-mvp/bonds.json --arb-map data/townhall-mvp/arb-id-map.json --dry-run`
   - Expected result: `{"ok": true, "count": 9, "activeCount": 8}`
3. Validate migration unit tests:
   - `python3 -m unittest -q scripts/tests/test_townhall_bond_migration.py`
   - Expected result: `Ran 3 tests ... OK`
4. Validate canonical envelope fields:
   - `schemaVersion == "bond.v1"`
   - `rows` array present
   - `count == len(rows)`
   - `activeCount` equals number of `status=active` rows

## Acceptance checklist
- [x] Migration tool runs in dry-run mode with expected counts
- [x] Unit tests pass for map loading, canonicalization, and missing-map hard fail
- [x] Canonical artifact contains expected schema envelope (`bond.v1`)
- [x] Runbook includes rollback path

## Rollback strategy
Use this if canonical output is malformed, missing required fields, or consumers fail after update.

1. Stop writers/readers that depend on canonical output (or pause scheduled update lane).
2. Keep `data/townhall-mvp/bonds.json` as source of truth (do **not** modify it during rollback).
3. Replace bad canonical artifact with last known-good copy:
   - Prefer a timestamped backup: `bonds.canonical.<ts>.json`
   - If no backup exists, regenerate from current legacy source:
     - `python3 scripts/townhall_bond_migrate.py --in data/townhall-mvp/bonds.json --arb-map data/townhall-mvp/arb-id-map.json --out data/townhall-mvp/bonds.canonical.json`
4. Re-run dry-run + unittest checks above.
5. Resume readers only after checks pass.

## Operator notes
- Missing `proposalId -> arbId` mapping must hard-fail (by design). Fix `arb-id-map.json` before retry.
- Canonicalization marks provenance via `sourceMode` and preserves deterministic ordering by `(arbId, lane, observedAtMs, sourceRef)`.
- For incidents, attach command output and artifact hashes to `TASK_LOG.md`.
- Batch envelope uses `schemaVersion: bond.v1.batch`; individual rows use `bond.v1`.
- Unit tests require PYTHONPATH adjustment: `PYTHONPATH=".archive:$PYTHONPATH"` when running from workspace root.
- All files are in `.archive/` path — runbook commands need `.archive/` prefix (e.g., `.archive/scripts/`, `.archive/data/`).

## Execution Evidence (2026-02-23T21:47 UTC)

### Step 1: Artifact checksums — PASS
```
bonds.json:           5fc3be9ce5fd62f327c9c693d2645b4d998cc5ecba7ccf7c022a87f38b09fbfe ✓
arb-id-map.json:      400c79cb24f805bac1ac05254011effe05758415ca564ec0f92d61296e23f897 ✓
bonds.canonical.json: a3b7c753b0b8a193013b8cc8afca35a5d5645578a94d24ec78c72ea9b90175d4 ✓
```

### Step 2: Dry-run migration — PASS
```
{"ok": true, "count": 9, "activeCount": 8}
```

### Step 3: Unit tests — PASS
```
test_canonicalize_legacy_rows ... ok
test_load_arb_id_map ... ok
test_missing_mapping_is_error ... ok
Ran 3 tests in 0.001s — OK
```
Invocation: `PYTHONPATH=".archive:$PYTHONPATH" python3 -m unittest discover -s .archive/scripts/tests -p "test_townhall_bond_migration.py" -v`

### Step 4: Canonical envelope — PASS
```
schemaVersion: bond.v1.batch ✓
rows: 9 items ✓
count == len(rows) == 9 ✓
activeCount == 8 ✓
All rows have valid bond.v1 fields ✓
Proposal 22: 2 bonds (yes=300 active, no=120 active) ✓
```
