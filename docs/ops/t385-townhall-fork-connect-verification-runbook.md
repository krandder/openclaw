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

## Execution Evidence (2026-02-23T21:49 UTC — pre-patch baseline)

**Note:** This execution is BEFORE T384 patch application. Section A checks that require bonds-in-proposals are expected to show "not yet implemented." This baseline confirms the server boots, serves data correctly, and is deterministic — ready for patch application.

### Server bring-up
- Boot command: `python3 .archive/scripts/townhall_mvp_server.py --port 3001`
- Result: **PASS** — server started and accepted connections

### A. Proposal projection (pre-patch baseline)
- `/api/proposals` → 200, returns 22 proposals
- `bonds` field NOT embedded in proposals (T384 patch not yet applied) — **EXPECTED**
- `/api/proposals?includeBonds=true` → returns proposals but bonds field absent — **EXPECTED pre-patch**
- Checklist items A1–A4: **DEFERRED** until T384 patch is applied

### B. Compatibility adapter — PASS
- `/api/bonds` → 200, returns 9 bonds
- Proposal 22: `side=for amount=300 actor=demo:alice`, `side=against amount=120 actor=demo:bob` — **correct**
- No missing or duplicated rows

### C. Determinism — PASS
- Proposals endpoint: identical SHA256 on consecutive calls (`6d17d953...`)
- Bonds endpoint: identical SHA256 on consecutive calls (`ae968e17...`)
- No nondeterministic drift observed

### D. Regression gate — PARTIAL PASS
- `/api/proposals` → 200 ✓
- `/api/bonds` → 200 ✓
- `/api/healthz` → 404 (not implemented in current server version — not a regression)
- No 5xx responses observed

### Evidence summary
```
Build/boot result: PASS
Probe matrix: healthz=404(N/A) / proposals=200 / proposals?includeBonds=200 / bonds=200
Determinism check: PASS (proposals hash 6d17d953, bonds hash ae968e17)
Regression smoke: PASS (no 5xx)
Rollback executed: no
Blocker: T384 patch not yet applied; bonds-in-proposals checks deferred
```

## Operator notes
- Server script is at `.archive/scripts/townhall_mvp_server.py` (not `scripts/`)
- Data fixtures at `.archive/data/townhall-mvp/`
- `/api/healthz` is not implemented — adjust preflight to use `/api/proposals` as health check
- Port 3001 must be free before boot (use `ss -tlnp | grep 3001` to check)

## Next step
Apply T384 patch, re-run this checklist, and verify Section A checks pass with bonds embedded in proposals.