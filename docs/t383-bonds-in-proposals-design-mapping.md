# T383 — TownHall PR fork/connect: canonical bonds-in-proposals design mapping

Date: 2026-02-18 (UTC)
Depends on: runtime inventory (`docs/t382-townhall-runtime-inventory.md`), canonical bond schema (`docs/t379-bond-schema-mapping.md`)

## Goal
Define deterministic implementation mapping from current TownHall proposal model to a **bonds embedded in proposals** model, with explicit data/schema/API deltas.

## Current model (baseline)
- Proposals live in a proposal store (`proposals.json` + API projections).
- Bonds are currently represented in a separate feed/storage shape (`bonds.json`-style rows and adapters).
- Joining proposal + bond state is done at read-time, causing mismatch/drift risk.

## Target model (canonical)
Proposal object becomes the aggregation root; bonds are represented as a normalized list under each proposal.

```json
{
  "id": "proposal-id",
  "arbId": "uint256-as-string",
  "title": "...",
  "status": "draft|active|queued|evaluating|settled",
  "bonds": {
    "schemaVersion": "proposal-bonds.v1",
    "items": [
      {
        "bondId": "stable-id",
        "lane": "yes|no",
        "amountWei": "uint256-as-string",
        "actor": { "address": "0x...", "label": "optional" },
        "status": "active|outbid|refundable|withdrawn|settled",
        "winnerSide": "yes|no|unknown",
        "payoutConditionId": "bytes32-hex-or-null",
        "createdAtMs": 0,
        "observedAtMs": 0,
        "txHash": "0x...-optional"
      }
    ],
    "summary": {
      "activeYesWei": "0",
      "activeNoWei": "0",
      "latestFlipAtMs": 0,
      "resolved": false
    },
    "sourceMode": "onchain|mock-file"
  }
}
```

## Deterministic mapping rules
1. **Join key**: `proposal.arbId` is canonical. If absent, resolve via explicit `proposalId -> arbId` map; if unresolved, hard-fail for canonical output.
2. **Legacy bond rows -> proposal.bonds.items**: convert each row through `bond.v1` normalization rules (from T379), then attach to proposal by `arbId`.
3. **Ordering**: stable sort by (`createdAtMs`, `txHash`, rowIndex fallback).
4. **Derived summary**: recompute `activeYesWei` / `activeNoWei` from latest active rows; never trust stale cached totals.
5. **Authority**: `sourceMode=onchain` rows override conflicting `mock-file` rows for same event identity.

## Storage/schema deltas
### Data files / storage
- Keep raw legacy bond feed for provenance only.
- New canonical projection: `proposal.bonds` embedded snapshot in proposal read model.
- Optional index for fast lookup: `arbId -> proposalId` map (append-only updates).

### Validation deltas
- New required fields on proposal read model: `arbId`, `bonds.schemaVersion`, `bonds.items[]` typed fields.
- Reject proposal projection if bond item has non-numeric `amountWei` or invalid `lane/status` enum.

## API deltas
### Read APIs
- `GET /proposals/:id` now includes `bonds` object by default.
- `GET /proposals` list should expose lightweight `bonds.summary` (not full items) unless `?includeBonds=true`.

### Compatibility
- Legacy `GET /bonds` endpoint can remain temporarily as derived/adapter view generated from embedded proposal bonds.
- Deprecation path: mark `/bonds` as non-canonical and read-only.

### Write/update path
- Bond events should be ingested via canonical event pipeline, then project into proposal document; no direct mutation of proposal summaries from UI code.

## Implementation slices
1. Add proposal read-model schema extension (`bonds` envelope + summary).
2. Implement mapper module: `legacyBondRow -> bond.v1 -> attach proposal by arbId`.
3. Add projection rebuild command to regenerate proposal snapshots deterministically.
4. Add API serialization gates (`includeBonds` controls payload size).
5. Add fixtures proving identical output across reruns (idempotent projection).

## Acceptance criteria for T383
- Explicit schema delta for proposal object documented.
- Deterministic mapping rules from existing model to bonds-in-proposals specified.
- API compatibility/deprecation path defined.
- Clear implementation slices for follow-on coding task (T384).

## Handoff to T384
T384 should implement the mapper/projection changes exactly against this contract, including:
- strict `arbId` resolution,
- deterministic ordering,
- recomputed summaries,
- read API payload gating (`includeBonds`).
