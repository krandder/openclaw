# T379 — Canonical Bond Schema + Mapping Rules

Date: 2026-02-18 (UTC)
Depends on: T378 inventory (`docs/t362-bonds-alignment-inventory.md`)

## Goal
Define one canonical bond representation for FutarchyArbitrator-driven workflows and explicit mapping rules from legacy Townhall `bonds.json` rows.

## Canonical source-of-truth policy
1. **Authoritative truth:** on-chain arbitration/evaluator state.
2. **Legacy file rows are adapter-only inputs:** they may be normalized for UI/history, but must be tagged non-authoritative.
3. **Never infer final winner from legacy rows alone:** final winner is derived from arbitration/evaluator + payout condition resolution.

## Canonical bond object (v1)

```json
{
  "schemaVersion": "bond.v1",
  "sourceMode": "onchain|mock-file",
  "arbId": "uint256-as-string",
  "proposalRef": {
    "proposalId": "optional string/int",
    "externalRef": "optional string"
  },
  "lane": "yes|no",
  "amountWei": "uint256-as-string",
  "currency": "WXDAI",
  "actor": {
    "address": "0x... or null",
    "label": "optional display label"
  },
  "tx": {
    "txHash": "0x... optional",
    "logIndex": "optional int",
    "blockNumber": "optional int"
  },
  "timestamps": {
    "createdAtMs": "epoch ms",
    "observedAtMs": "epoch ms",
    "settledAtMs": "optional epoch ms"
  },
  "status": "active|outbid|refundable|withdrawn|settled",
  "winnerSide": "yes|no|unknown",
  "payoutConditionId": "bytes32-hex or null",
  "provenance": {
    "sourcePath": "optional file or contract/event path",
    "notes": "optional string"
  }
}
```

## Field semantics
- `arbId`: canonical arbitration identifier (required, stable join key).
- `lane`: normalized from bid side (`yes`/`no`).
- `amountWei`: canonical integer amount in wei-like units (string for lossless transport).
- `status`:
  - `active`: currently winning side bond for that lane.
  - `outbid`: superseded by opposite-side flip.
  - `refundable`: eligible to withdraw from pull-payment accounting.
  - `withdrawn`: refund already claimed.
  - `settled`: final settlement credited.
- `winnerSide`: set only when known from canonical evaluator/arbitration resolution (`unknown` otherwise).
- `sourceMode`:
  - `onchain` = canonical/authoritative row.
  - `mock-file` = legacy adapter row.

## Mapping from legacy Townhall `bonds.json` (deterministic)

| Legacy field | Canonical field | Rule |
|---|---|---|
| `proposalId` | `proposalRef.proposalId` | Copy as string |
| `proposalId` + ID map | `arbId` | Resolve via explicit map table (required); if absent => mapping error |
| `side` | `lane` | lowercase normalize: `YES`/`yes` -> `yes`; `NO`/`no` -> `no` |
| `amount` | `amountWei` | parse integer string/number; reject negatives/non-numeric |
| `actor` | `actor.label` | copy raw label; `actor.address=null` unless validated address exists |
| `timestamp`/`createdAt` | `timestamps.createdAtMs` | parse to epoch ms; fallback `observedAtMs` if missing |
| file row index | `tx.logIndex` (optional) | only for stable sort when no chain log exists |
| n/a | `schemaVersion` | constant `bond.v1` |
| n/a | `sourceMode` | constant `mock-file` |
| n/a | `currency` | constant `WXDAI` for normalized bond amounts |
| n/a | `status` | default `active` for latest winning record per lane, else `outbid` |
| n/a | `winnerSide` | `unknown` unless canonical settlement imported |
| n/a | `payoutConditionId` | null unless canonical mapping is available |

## Required ID mapping table (legacy proposalId -> arbId)
Maintain an explicit table in adapter config (not inferred heuristically):

```json
{
  "schemaVersion": "arb-id-map.v1",
  "items": [
    { "proposalId": "22", "arbId": "22", "notes": "example; must be verified" }
  ]
}
```

Rules:
1. Missing mapping is a hard error for canonicalized output.
2. No one-to-many rows (`proposalId` must resolve to exactly one `arbId`).
3. Changes must be auditable (append-only changelog recommended).

## Migration rules (legacy -> canonical stream)
1. Load legacy rows, validate required fields.
2. Normalize with the table above.
3. Add `sourceMode=mock-file` + provenance metadata.
4. Sort deterministically by (`createdAtMs`, fallback row index).
5. Recompute lane-local active/outbid status in order.
6. If canonical settlement exists for `arbId`, enrich `winnerSide`, `payoutConditionId`, and mark settled/refundable states accordingly.
7. Emit canonical rows only; keep raw legacy row only in provenance/debug storage.

## Conflict resolution
- If legacy row conflicts with on-chain observed amount/side for same event window, prefer `onchain` row and keep legacy as non-authoritative evidence.
- UI should display provenance badge when showing `mock-file` rows.

## Acceptance checks for T379
- Canonical schema includes required arbitration identifiers and payout lane fields.
- Deterministic mapping table from legacy Townhall fields is defined.
- Migration path marks non-canonical provenance explicitly (`sourceMode=mock-file`).
- Clear hard-fail behavior for missing `proposalId -> arbId` mapping.

## Next step for T380
Implement adapter/migration code to:
1. Enforce `arb-id-map.v1` resolution.
2. Convert legacy rows to `bond.v1` shape.
3. Add validation + fixtures proving deterministic status recomputation and provenance tagging.
