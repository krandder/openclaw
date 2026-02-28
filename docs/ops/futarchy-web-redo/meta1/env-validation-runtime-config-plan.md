# WEBREDO-M1-09 — Shared Env Validation + Runtime Config Loader Plan

Date: 2026-02-28  
Task: T629  
Parent: T596 (META-1)

## Objective

Define one shared environment schema + runtime config loading system for all Futarchy Web Redo apps/packages so every surface starts with deterministic config, fails safely, and preserves strict client/server secret boundaries.

---

## 1) Shared package scope

Target package: `packages/runtime-config`

Proposed modules:

- `src/schema/`
  - common primitives (URL, address, chain id list, enum parsers)
  - per-surface schemas (`landing`, `townhall`, `markets`, `fao`, `api`, `indexer`, `jobs`)
- `src/policy/`
  - environment policy matrix (`local`, `staging`, `production`, `ci-test`)
  - required/optional/forbidden taxonomy logic
- `src/loaders/`
  - `loadServerConfig(surface, env, profile)`
  - `loadPublicConfig(surface, env, profile)`
- `src/validation/`
  - startup validator pipeline
  - structured error formatter
  - redaction helpers
- `src/contracts/`
  - typed slices consumed by shared packages (`wallet`, `data`, `contracts`, `telemetry`, `flags`)

Public API:

- `validateRuntimeEnv(input): ValidationResult`
- `loadServerConfig(surface, profile): ServerConfig`
- `loadPublicConfig(surface, profile): PublicConfig`
- `getConfigSlice(config, slice): Slice`
- `redactConfig(config): RedactedConfig`

---

## 2) Required/optional taxonomy by surface

Classification used in all schemas:

- `required.hard` → startup must fail when missing/invalid
- `required.soft` → startup allowed only in explicit degraded mode
- `optional` → default/omit with warning
- `forbidden` → presence is a config error for that surface/profile

### 2.1 Common baseline (all server surfaces)

- `NODE_ENV` → `required.hard` (`development|test|production`)
- `APP_ENV` → `required.hard` (`local|staging|production|ci-test`)
- `LOG_LEVEL` → `optional` (default `info`)
- `CHAIN_ID_DEFAULT` → `required.hard`
- `SUPPORTED_CHAIN_IDS` → `required.hard`
- `CONFIG_SCHEMA_VERSION` → `required.hard`

### 2.2 Surface-specific requirements

**Landing (`futarchy.ai`)**

- `NEXT_PUBLIC_APP_BASE_URL` → `required.hard`
- `NEXT_PUBLIC_TOWNHALL_URL` → `required.hard`
- `NEXT_PUBLIC_MARKETS_URL` → `required.hard`
- `NEXT_PUBLIC_FAO_URL` → `required.hard`
- write-scoped keys (DB service keys, signer keys) → `forbidden`

**Townhall (`townhall.futarchy.ai`)**

- governance read endpoint(s) (`SUBGRAPH_URL_*`/adapter endpoint) → `required.hard`
- proposal write relay/admin API URL → `required.hard` for privileged flows
- `NEXT_PUBLIC_WALLETCONNECT_PROJECT_ID` → `required.hard` if walletconnect enabled
- dispute/oracle optional integrations → `required.soft`

**Markets (`markets.futarchy.ai`)**

- market data endpoint + fallback endpoint list → `required.hard`
- quote/simulation endpoint (if off-chain assisted) → `required.hard`
- tx guardrail config (`MAX_SLIPPAGE_BPS_DEFAULT`, etc.) → `required.hard`
- advanced analytics provider token → `required.soft`

**FAO (`fao.futarchy.ai`)**

- treasury/portfolio data endpoint(s) → `required.hard`
- token sale/exit contract manifest reference → `required.hard`
- wallet connector public config → `required.hard`
- vesting analytics integration → `required.soft`

**API / Worker surfaces (`api`, `indexer`, `jobs`)**

- private RPC/API credentials → `required.hard`
- DB connection + write role credentials → `required.hard`
- queue/broker credentials (if enabled) → `required.hard`
- client-only env (`NEXT_PUBLIC_*`) → `forbidden`

### 2.3 Cross-cutting domain sets

- **Contracts**
  - `CONTRACT_MANIFEST_URI` → `required.hard`
  - `CONTRACT_MANIFEST_CHECKSUM` → `required.hard` in `staging/production`, optional in `local`
- **Telemetry**
  - telemetry endpoint → `required.soft` in `local/staging`, `required.hard` in `production`
  - write tokens are server-only, never public
- **Feature Flags**
  - provider key or local file path → `required.hard` for staged rollout surfaces

---

## 3) Runtime profile policy

- `local`
  - allows controlled defaults and mocked endpoints
  - does not allow production-tagged credentials
- `staging`
  - schema shape must match production
  - permits staging credentials only
- `production`
  - strict validation (all hard requirements + forbidden checks)
  - degraded mode disabled unless explicitly approved
- `ci-test`
  - deterministic fixture config
  - missing external integrations can be replaced by test adapters

---

## 4) Startup validation behavior + failure policy

Validation pipeline:

1. read raw env input
2. normalize/coerce values (booleans, numbers, URLs, arrays)
3. apply surface schema rules
4. apply profile policy (`required.hard/soft/optional/forbidden`)
5. enforce cross-field invariants
   - if walletconnect enabled → require project id
   - if telemetry export enabled → require endpoint + token on server surfaces
   - if checksum enforcement enabled → require manifest checksum
6. build immutable config object + typed slices

Failure policy:

- `required.hard` failure:
  - fail closed (non-zero exit)
  - do not bind HTTP listener or worker loop
  - emit redacted structured startup error
- `required.soft` failure:
  - enter `degradedMode=true` only if `ALLOW_DEGRADED_MODE=true`
  - emit explicit degraded capabilities list
  - in production, default policy is deny degraded mode
- `optional` missing:
  - apply default
  - emit startup warning + metric
- `forbidden` present:
  - fail in `staging/production`
  - warn (config hygiene violation) in `local` if policy permits

Health exposure (`/health/config`, internal-only):

- schema version
- surface + profile
- degraded mode flag
- missing optional count
- never raw secret values

---

## 5) Secrets boundary + non-secret separation

### 5.1 Secret classes (server-only)

Never available to client bundles:

- private RPC keys/tokens
- DB service role credentials
- signing/private keys
- privileged telemetry/observability ingest tokens
- queue broker auth credentials

### 5.2 Public non-secret classes

Allowed for client runtime:

- public app URLs and route destinations
- public chain metadata (`chainId`, explorer URL)
- explicit public feature flags
- version/build metadata

### 5.3 Enforcement rules

- public config must be generated by `loadPublicConfig`, never by direct `process.env` reads in UI code
- only allowlisted keys may enter public config artifact
- denylist guard rejects accidental inclusion of secret-shaped names (`*_SECRET`, `*_TOKEN`, `*_PRIVATE_KEY`, service-role keys, signer keys)
- server config may include secrets but logs/errors always pass through `redactConfig`

---

## 6) Consumption contract across packages

Shared packages must consume typed config slices only:

- `contract-client` → contract manifest + chain adapter slice
- `wallet-connector` → wallet/public chain slice
- `data-access` → endpoint/fallback/retry slice
- `telemetry-hooks` → telemetry slice
- app shell → routing + feature flag slice

Rule: direct `process.env` access outside `packages/runtime-config` is disallowed by lint/CI guard.

---

## 7) Test and rollout plan

Validation tests:

- valid fixtures for every `(surface, profile)` pair
- hard-fail fixtures for missing/invalid `required.hard`
- forbidden-variable fixtures

Boundary tests:

- assert public loader output never contains server secret keys
- assert redaction in startup error logs and debug dumps

Startup behavior tests:

- fail-closed path exits non-zero before service bootstrap
- degraded mode requires explicit allow flag

Rollout:

1. ship shared package and wire `markets` first (canary)
2. migrate `townhall`, `fao`, `landing`
3. migrate `api/indexer/jobs`
4. enforce lint/CI rule and block raw env access outside package

---

## 8) Acceptance mapping (T629)

- **Required/optional taxonomy by surface**: defined via class model + per-surface requirements and profile matrix.
- **Startup validation behavior and failure policy**: deterministic validation pipeline, fail-closed hard failures, explicit degraded-mode handling.
- **Secrets boundary and non-secret separation**: explicit server-only vs public classes, allowlist/denylist enforcement, redaction and public loader restrictions.