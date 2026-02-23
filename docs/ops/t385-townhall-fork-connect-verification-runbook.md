# T385 — TownHall PR fork/connect: verification checklist + operator runbook

Date: 2026-02-18 (UTC)
Depends on: `docs/t384-townhall-bonds-in-proposals-patch-draft.md`

## Objective
Provide a deterministic verification + rollback runbook for validating TownHall fork/connect behavior on the local deployment (`http://localhost:3001`) before and after patch apply.

## Scope
- Verify the server boots and serves expected API surfaces.
- Verify proposal->bonds projection and compatibility adapter behavior.
- Verify no regressions on dashboard/API smoke paths.
- Provide safe rollback steps and evidence template.

## Preflight
1. Ensure working tree is clean (or changes are intentionally staged).
2. Confirm required files exist:
   - `scripts/townhall_mvp_server.py`
   - `scripts/townhall_proposal_schema.py`
   - `data/townhall-mvp/` fixtures (including proposals/bonds map).
3. Confirm service can bind `:3001` (no conflicting process).

## Bring-up procedure
1. Start TownHall server on `:3001`.
2. Health probe:
   - `GET /api/healthz` returns 200.
3. Baseline API probes:
   - `GET /api/proposals`
   - `GET /api/proposals?includeBonds=true`
   - `GET /api/bonds`

## Verification checklist (pass/fail)

### A. Proposal projection integrity
- [ ] `/api/proposals` returns items with `bonds.summary` only (no large `items` array by default).
- [ ] `/api/proposals?includeBonds=true` returns full `bonds.items` payload.
- [ ] `bonds.schemaVersion` present and stable (`proposal-bonds.v1`).
- [ ] `summary.activeYesWei` + `summary.activeNoWei` are deterministic across repeated calls.

### B. Compatibility adapter integrity
- [ ] `/api/bonds` still returns a consumable list for legacy consumers.
- [ ] Returned compatibility payload is derived from proposal-embedded bonds.
- [ ] No missing/duplicated bond rows in adapter output for same fixture inputs.

### C. Determinism + idempotence
- [ ] Two consecutive runs with unchanged fixtures produce same totals/counts/order.
- [ ] Sorting is deterministic (stable order for equal timestamps using tie-breakers).
- [ ] No nondeterministic fields drift except allowed timestamps in logs/metadata.

### D. Regression gate
- [ ] Existing dashboard/API smoke script passes (if present: `scripts/townhall_ci_smoke.sh`).
- [ ] No new 5xx responses in key routes during probe window.
- [ ] No unrelated endpoint regressions observed.

## Failure signatures and triage
- Missing `arbId` mapping -> projection drops rows unexpectedly.
  - Check `arb-id-map` fixture and strict mapping path.
- Summary mismatch between list/detail routes.
  - Recompute path drift; validate summary is recomputed from active items only.
- Payload bloat on `/api/proposals`.
  - Ensure default path strips full `bonds.items` unless `includeBonds=true`.

## Rollback procedure (safe)
1. Stop server process.
2. Revert TownHall patch commit(s) (or checkout previous known-good commit).
3. Restore baseline fixtures if they were modified.
4. Start server on `:3001` again.
5. Re-run minimum probes:
   - `/api/healthz`
   - `/api/proposals`
   - `/api/bonds`
6. Record rollback reason and exact failing signature in `TASK_LOG.md`.

## Evidence template (to paste into TASK_LOG)
- Build/boot result: PASS|FAIL
- Probe matrix: healthz/proposals/proposals?includeBonds/bonds
- Determinism check: PASS|FAIL (include counts/hash/ordering notes)
- Regression smoke: PASS|FAIL
- Rollback executed: yes|no
- Blocker/dependency (if failed): <exact dependency required>

## Acceptance criteria for T385
- This runbook exists and is actionable end-to-end.
- Verification checklist covers projection, adapter, determinism, and regression.
- Rollback steps are explicit and bounded.
- Evidence template is ready for operator/task-log use.

## Next step
Use this checklist while executing implementation and verification tasks in the TownHall lane; capture PASS/FAIL evidence in `TASK_LOG.md` for deterministic closure.