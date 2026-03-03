# WEBREDO-M6-01 — Unified Endpoint Contract Spec (charts/subgraph/checkpoint)

Task: T701  
Parent: T601 (META-6)  
Status: Execution-ready  
Date: 2026-03-03  
Owner: coder

## 1) Objective

Define a unified endpoint contract consumed by charts, subgraph, and checkpoint clients with deterministic response semantics.

Scope:
- canonical request/response schema,
- version compatibility strategy,
- explicit error and staleness signaling fields.

Non-goals:
- replacing downstream client rendering logic,
- provider-specific transport optimizations,
- undocumented ad-hoc response shapes.

---

## 2) Canonical request/response schema (required)

### 2.1 Endpoint envelope

Canonical endpoint family:
- `GET /api/v1/unified/{resource}`
- `POST /api/v1/unified/query` (for complex multi-resource requests)

All responses must use a common envelope:
- `requestId`
- `traceId`
- `resource`
- `asOf`
- `schemaVersion`
- `compatVersion`
- `data`
- `meta`
- `errors[]`
- `warnings[]`

### 2.2 Canonical request fields

Required request fields:
- `resource` (`charts|subgraph|checkpoint|composite`)
- `networkId`
- `marketId` (when resource-scoped)
- `fromTs` / `toTs` (time-bounded queries)
- `resolution` (when timeseries)
- `cursor` (for pagination)
- `clientVersion`
- `acceptSchemaVersion` (optional explicit negotiation)

Optional request controls:
- `consistency` (`eventual|strong`)
- `maxStalenessMs`
- `includeDiagnostics` (bool)

### 2.3 Canonical `data` shapes by resource

#### charts
- `series[]` with points: `{ ts, open, high, low, close, volume }`
- `spot`: `{ ts, price, source }`
- `range`: `{ fromTs, toTs, resolution }`

#### subgraph
- `entities[]`
- `pageInfo`: `{ cursor, hasNextPage }`
- `indexing`: `{ headBlock, indexedBlock, lagBlocks }`

#### checkpoint
- `checkpoint`: `{ id, ts, blockNumber, stateHash }`
- `status`: `{ finalized, finalizedTs }`

#### composite
- resource-keyed object combining above with synchronized `asOf` semantics.

### 2.4 Canonical `meta` contract

`meta` must include:
- `sourcePrecedenceUsed[]`
- `stalenessMs`
- `consistencyLevel`
- `partial` (bool)
- `pagination` (if applicable)
- `policyVersion`

### 2.5 Deterministic response semantics

Rules:
- same normalized request + same backing snapshot => byte-equivalent `data` and deterministic `meta` fields,
- ordering of arrays must be deterministic (timestamp asc unless explicitly requested),
- numeric precision policy fixed and versioned,
- nullability explicit in schema, no implicit field omission for required keys.

### 2.6 Pagination and ordering

- cursor-based pagination only for large collections,
- stable sort keys must be defined per resource,
- replay with same cursor and unchanged snapshot returns identical page.

### 2.7 Transport/status semantics

- HTTP status codes reflect transport/protocol class,
- domain/data errors belong in envelope `errors[]`,
- partial success represented by `meta.partial=true` + warnings/errors context.

---

## 3) Version compatibility strategy (required)

### 3.1 Version dimensions

- `schemaVersion` — response schema shape,
- `compatVersion` — semantic behavior contract,
- `policyVersion` — staleness/error/ordering policy knobs.

### 3.2 Compatibility guarantees

- minor schema versions must be backward-compatible additive changes,
- major schema version may remove/rename fields and requires explicit client opt-in,
- compatVersion changes that alter semantics require release note + migration guidance.

### 3.3 Version negotiation

Client may send:
- `acceptSchemaVersion`
- `acceptCompatVersion`

Server behavior:
1. if exact supported -> serve exact,
2. if not exact and compatible fallback exists -> serve closest compatible and declare in `meta`,
3. otherwise return deterministic version error.

Fail-closed compatibility rule:
- server MUST NOT silently coerce across major `schemaVersion` boundaries; unsupported major requests return `VERSION_UNSUPPORTED` with no partial data payload.

### 3.4 Deprecation lifecycle

- announce deprecation window with dates,
- expose deprecation warnings in `warnings[]` before cutoff,
- after cutoff, unsupported versions return hard version error with migration hint.

### 3.5 Contract testing matrix

Maintain compatibility test matrix:
- server version x client version x resource type,
- verify schema validation + semantic invariants,
- block release on incompatible unapproved deltas.

### 3.6 Migration policy

For breaking changes:
- publish migration map old->new fields,
- provide dual-write/dual-read window where feasible,
- include sample requests/responses per version.

---

## 4) Explicit error/staleness signaling fields (required)

### 4.1 Error object contract

Each `errors[]` item must include:
- `code`
- `messageKey`
- `severity` (`info|warning|error|critical`)
- `resource`
- `retryable` (bool)
- `fieldPath` (optional)
- `details` (safe diagnostic payload)

### 4.2 Warning object contract

Each `warnings[]` item must include:
- `code`
- `messageKey`
- `resource`
- `expiresAt` (if time-bound)

### 4.3 Staleness signaling fields

Required fields for staleness transparency:
- `meta.stalenessMs`
- `meta.maxStalenessAllowedMs`
- `meta.stalenessClass` (`fresh|stale|expired|unknown`)
- `meta.asOfSourceTs`
- `meta.fallbackSourceUsed` (bool)

### 4.4 Staleness policy semantics

- `fresh`: staleness <= threshold,
- `stale`: threshold exceeded but usable by policy,
- `expired`: exceeds hard limit; may return partial/no data,
- `unknown`: source timestamp unavailable/untrusted.

When `expired|unknown` for critical data:
- include blocking error code,
- set `meta.partial=true` if partial data included,
- include explicit client guidance in warning/error message keys.

### 4.5 Error classes

Canonical classes:
- `VERSION_UNSUPPORTED`
- `VALIDATION_FAILED`
- `RESOURCE_NOT_FOUND`
- `UPSTREAM_TIMEOUT`
- `UPSTREAM_INCONSISTENT`
- `DATA_STALE_EXPIRED`
- `PARTIAL_DATA`

### 4.6 Retry and idempotency hints

Response may include retry hints:
- `meta.retryAfterMs`
- `meta.idempotencyKeyEcho` (when applicable)

Retry guidance must be deterministic and bounded by policy.

---

## 5) Auditability and observability

Required telemetry:
- `unified_endpoint_request`
- `unified_endpoint_response`
- `unified_endpoint_partial_response`
- `unified_endpoint_version_fallback`
- `unified_endpoint_staleness_exceeded`

Required dimensions:
- resource
- schemaVersion/compatVersion
- statusClass
- stalenessClass
- partial
- latencyMs

Traceability:
- `requestId` and `traceId` must be present in logs and response envelope.

---

## 6) Validation scenarios

1. Same request, same snapshot replay:
   - byte-equivalent `data` and deterministic `meta`.
2. Client requests unsupported schema version:
   - deterministic version error with migration hint.
3. Upstream timeout for one composite component:
   - partial response with explicit error + staleness fields.
4. Staleness exceeds allowed max:
   - `stalenessClass=expired`, blocking error signaled.
5. Cursor pagination replay:
   - identical ordering/page for unchanged snapshot.

---

## 7) Acceptance mapping

- **Canonical request/response schema** → Section 2 defines envelope, request fields, resource data shapes, ordering, and transport semantics.
- **Version compatibility strategy** → Section 3 defines version dimensions, negotiation, deprecation lifecycle, and compatibility testing.
- **Explicit error/staleness signaling fields** → Section 4 defines error/warning contracts, staleness classes/fields, and retry hints.
