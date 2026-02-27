# T663 — FAO Historical Activity Feed Spec (Indexed Data)

Date: 2026-02-26 UTC  
Parent: T598 (META-3)

## Objective
Define a historical activity feed for FAO surfaces that is sourced from indexed data and provides:
- canonical event taxonomy
- deterministic ordering guarantees
- attribution and completeness metadata
- robust pagination/fetch behavior
- clear stale/index-gap user signaling

Primary surface:
- `fao.futarchy.ai`

Related references:
- `townhall.futarchy.ai` (governance actions)
- `markets.futarchy.ai` (market-linked events)

---

## 1) Scope and user outcomes

Primary users:
- treasury operator
- governance moderator/admin
- auditor (read-only)

Required outcomes:
1. view accurate event history for any selected time range
2. understand who/what caused each event (attribution)
3. trust ordering when multiple events share close timestamps
4. detect when history may be incomplete due to indexing lag/gaps

---

## 2) Canonical event taxonomy

Event code format:
`FAO_<DOMAIN>_<ACTION>`

Minimum taxonomy groups:

## 2.1 Treasury events
- `FAO_TREASURY_DEPOSIT`
- `FAO_TREASURY_WITHDRAWAL`
- `FAO_TREASURY_TRANSFER`
- `FAO_TREASURY_REBALANCE`
- `FAO_TREASURY_VALUATION_SNAPSHOT`

## 2.2 Governance events
- `FAO_GOV_PROPOSAL_LINKED`
- `FAO_GOV_PROPOSAL_APPROVED`
- `FAO_GOV_PROPOSAL_REJECTED`
- `FAO_GOV_BUDGET_COMMITMENT_CREATED`
- `FAO_GOV_BUDGET_COMMITMENT_SETTLED`

## 2.3 Market-linked events
- `FAO_MARKET_POSITION_OPENED`
- `FAO_MARKET_POSITION_CLOSED`
- `FAO_MARKET_SETTLEMENT_APPLIED`
- `FAO_MARKET_PNL_REALIZED`

## 2.4 System/index events (for completeness transparency)
- `FAO_SYS_INDEXER_CATCHUP_STARTED`
- `FAO_SYS_INDEXER_CATCHUP_COMPLETED`
- `FAO_SYS_INDEX_GAP_DETECTED`
- `FAO_SYS_INDEX_GAP_RESOLVED`

Each event type must include a schema contract with required fields and attribution source.

---

## 3) Event record schema and attribution

Required fields per feed event:
- `eventId` (globally unique)
- `eventCode`
- `domain` (`treasury|governance|market|system`)
- `occurredAtUtc` (source event time)
- `indexedAtUtc` (ingest/index completion time)
- `blockNumber` (nullable for off-chain events)
- `transactionHash` (nullable)
- `logIndex` (nullable)
- `sequence` (monotonic tie-breaker)
- `actorType` (`user|service|contract|system`)
- `actorId` (or pseudonymous equivalent)
- `subjectType` (`proposal|wallet|position|obligation|system`)
- `subjectId`
- `summary`
- `details` (structured object)
- `sourceSystem`
- `correlationId`
- `completenessState` (`complete|partial|suspect`)

Attribution rules:
1. if human-triggered, include actor user identifier and role snapshot
2. if contract-triggered, include contract address/name mapping
3. if system-triggered, include service identity and run id
4. unknown attribution must be explicit (`actorType=system`, reason code)

---

## 4) Ordering guarantees

Primary ordering:
1. `occurredAtUtc` descending
2. `blockNumber` descending (if present)
3. `logIndex` descending (if present)
4. `sequence` descending (always present)

Guarantees:
- deterministic ordering for identical timestamps
- stable ordering across page fetches for same query window
- no reordering of previously emitted items except explicit correction events

Late-arrival policy:
- if older source event arrives late, insert at its canonical position
- emit a synthetic system marker (`FAO_SYS_INDEXER_CATCHUP_COMPLETED`) when backfill changes visible window ordering
- UI must show "history updated due to backfill" indicator when applicable

---

## 5) Completeness model

Feed-level completeness states:
- `complete`: index coverage meets SLO for query window
- `partial`: known lag but no confirmed gap
- `suspect`: confirmed index gap or source outage affecting window

Event-level completeness:
- each event may independently carry `complete|partial|suspect`
- suspect events require `completenessReasonCode`

Required reason codes:
- `AF_GAP_BLOCK_RANGE_MISSING`
- `AF_GAP_SOURCE_OUTAGE`
- `AF_GAP_BACKFILL_IN_PROGRESS`
- `AF_GAP_ATTRIBUTION_UNAVAILABLE`

---

## 6) Pagination and fetch strategy

Pagination model:
- cursor-based (no offset pagination)

Request parameters:
- `fromUtc` (optional)
- `toUtc` (optional)
- `eventCodes[]` (optional filters)
- `domains[]` (optional)
- `subjectId` (optional)
- `cursor` (opaque)
- `limit` (default 50, max 200)

Response fields:
- `items[]`
- `nextCursor` (nullable)
- `hasMore`
- `windowCompletenessState`
- `windowCoverage` (`fromIndexedBlock` / `toIndexedBlock` where relevant)
- `generatedAtUtc`

Fetch behavior:
1. initial load uses newest-first window (`toUtc=now`)
2. infinite scroll fetches older pages via `nextCursor`
3. pull-to-refresh (or periodic refresh) fetches newer items since top cursor
4. dedupe by `eventId` on client merge

Consistency expectation:
- cursor must encode ordering keys to prevent item duplication/skips across refreshes

---

## 7) Stale/index-gap user signaling

## 7.1 Feed-level indicators

Display persistent status banner when feed not complete:
- **Fresh/Complete (green)**
- **Lagging/Partial (yellow)**
- **Gap Detected/Suspect (red)**

Banner must include:
- last index update time
- affected range (time/block)
- link to diagnostics detail

## 7.2 Row-level indicators

Event rows may show chips:
- `late-arrival`
- `attribution-partial`
- `gap-adjacent`

Tooltip must explain user impact in plain language.

## 7.3 UX behavior during suspect gaps

When `suspect`:
1. keep feed readable (do not hide history)
2. freeze "export complete history" action or label as partial
3. show operator call-to-action: "View index diagnostics"
4. log acknowledgement if operator dismisses warning

---

## 8) Diagnostics and operator visibility

Operator diagnostics panel must expose:
- indexer head (source vs indexed)
- lag in blocks and seconds
- known missing ranges
- backfill job status
- last successful attribution enrichment run
- incident link(s) if active

Role visibility:
- operator/admin/auditor: full diagnostics
- non-privileged users: banner-level status only

---

## 9) Performance and reliability requirements

- initial page p95 <= 1.5s
- next-page fetch p95 <= 800ms
- refresh for newest items p95 <= 700ms
- ordering consistency violations: 0 tolerated (must trigger incident)
- stale/gap status refresh interval <= 30s

---

## 10) Auditability requirements

Log the following as immutable audit events:
- feed query execution metadata (for admin/operator troubleshooting)
- gap detection state transitions
- backfill start/complete markers
- manual operator acknowledgements of partial/suspect warnings

Required audit fields:
- `auditEventId`
- `timestampUtc`
- `actorId` (system/user)
- `action`
- `queryContextHash`
- `completenessStateBefore`
- `completenessStateAfter`
- `correlationId`
- `incidentRef` (nullable)

---

## 11) Acceptance mapping (T663)

- **Event taxonomy and ordering guarantees**
  - Covered in sections 2 and 4

- **Pagination/fetch strategy**
  - Covered in section 6

- **Stale/index-gap user signaling**
  - Covered in section 7
