# Proposal 22 — Current-State Facts & Constraints

Source target: `http://100.71.71.17:3001/proposals?proposalId=22`

Evidence collected from API endpoints behind the UI:
- `GET /api/proposals` (filtered locally for `id=22`)
- `GET /api/bonds?proposalId=22`
- `GET /api/bonds/summary?proposalId=22`
- `GET /api/activity?proposalId=22`

## Current-state facts (source-backed)

1. Proposal `id=22` exists with title **"Demo v0.1 — deterministic walkthrough"**.
2. Current proposal `status` is **`closed`**.
3. `settlementStatus` is **`unsettled`** and `settledAt` is `null`.
4. `marketMode` is **`futarchy-ready`**.
5. Creator is `demo:script:v0.1`; created at `2026-02-16T20:22:18.848823+00:00`.
6. Exactly two bonds are present for proposal 22 in bond listing:
   - `for`: `300` by `demo:alice` (idempotency key `demo-v01-22-for`)
   - `against`: `120` by `demo:bob` (idempotency key `demo-v01-22-against`)
7. Bond summary reports:
   - `forTotal=300`
   - `againstTotal=120`
   - `netSignal=180`
8. Participant-level net signals in summary:
   - `demo:alice`: `+300`
   - `demo:bob`: `-120`
9. Activity stream for proposal 22 shows deterministic sequence:
   - created (`status=draft`, `marketMode=standard`)
   - bond placed (`for=300`)
   - bond placed (`against=120`)
   - proposal closed (`draft -> closed`)
   - market mode upgraded (`standard -> futarchy-ready`)

## Constraints / assumptions visible from current state

- Proposal is already **closed**, so additional lifecycle transitions (e.g., further drafting) are constrained by close-state rules.
- Market mode for proposal 22 is already **futarchy-ready**; downstream steps can assume upgraded mode is set.
- Settlement has **not** happened (`unsettled`), so any settlement-dependent conclusions are premature.
- This snapshot is based on server API state at extraction time; values may drift if new events are later recorded.

## Unknowns / gaps (explicit)

- Unknown exact rules for reopening/altering a closed proposal from this API alone.
- Unknown settlement mechanism/triggers and who is authorized to execute settlement.
- Unknown if additional hidden/admin-only fields exist that are not returned in these endpoints.
- Unknown whether `proposalId` query param on `/api/proposals` is intentionally unsupported or currently ignored by server implementation.

## Raw snapshot (condensed)

- Proposal 22 core: `status=closed`, `settlementStatus=unsettled`, `marketMode=futarchy-ready`
- Totals: `for=300`, `against=120`, `net=180`
- Latest lifecycle actions: `closed`, then `market_mode_upgraded`
