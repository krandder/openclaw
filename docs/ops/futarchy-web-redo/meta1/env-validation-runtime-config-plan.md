# WEBREDO-M1-09 — Shared Env Validation + Runtime Config Loader Plan

Date: 2026-02-26  
Task: T629  
Parent: T596 (META-1)

## Objective

Define a shared environment schema validation system and runtime config loader used by all Futarchy apps/packages, with strict startup gating, explicit secret boundaries, and deterministic config behavior across environments.

---

## 1) Shared package boundary

Target package: `packages/runtime-config`

Modules:

- `src/schema/`
  - typed env schemas per surface
- `src/loaders/`
  - server env loader
  - client public-config loader
- `src/validation/`
  - startup validation, error formatting, redaction
- `src/policies/`
  - required/optional variable policy by environment
- `src/testing/`
  - schema fixtures and startup failure tests

Core exports:
- `loadServerConfig(surface, env)`
- `loadClientConfig(surface, publicEnv)`
- `validateConfig(surface, mode)`
- `redactConfigForLogs(config)`

---

## 2) Required/optional var taxonomy by surface

Surfaces:
- `landing` (`futarchy.ai`)
- `townhall`
- `markets`
- `fao`
- shared backend/worker surfaces (`indexer`, `jobs`, `api`)

Variable classes:
- `required.hard`: startup must fail if missing/invalid
- `required.soft`: startup allowed only in degraded mode with explicit flag
- `optional`: defaulted and logged as warning if absent
- `forbidden`: must not be present for that surface/environment

## 2.1 Global core vars (all server surfaces)

Examples:
- `NODE_ENV` (required.hard; enum)
- `APP_ENV` (`dev|staging|prod`, required.hard)
- `CHAIN_ID_DEFAULT` (required.hard)
- `LOG_LEVEL` (optional; default `info`)

## 2.2 Data provider vars

- Subgraph endpoints per chain:
  - required.hard for `markets`, `townhall`, `fao` (at least one primary source)
- Checkpoint endpoints:
  - required.soft where used as primary market feed
- Supabase URL/key:
  - server key required.hard for server surfaces using Supabase writes
  - anon key only required for client surfaces that directly read public views

## 2.3 Wallet/chain vars

- supported chain allowlist (required.hard)
- WalletConnect project ID (required.hard for client surfaces with walletconnect enabled)
- Safe app metadata (required.soft for surfaces embedding safe workflows)

## 2.4 Contract/client vars

- contracts manifest version or URL (required.hard)
- manifest signature/checksum (required.hard in prod)

## 2.5 Telemetry vars

- telemetry endpoint/token:
  - required.soft for non-critical environments
  - required.hard in prod if observability SLO requires it

## 2.6 Feature flag vars

- feature flag provider key/local fallback path (required.hard for staged rollout surfaces)

---

## 3) Environment profile matrix

Profiles:
- `local`
- `staging`
- `production`
- `ci-test`

Policy highlights:

- `local`: allows more optional defaults; never allows fake prod secrets.
- `staging`: mirrors prod schema shape; allows controlled test credentials.
- `production`: strict required.hard enforcement; forbidden debug/test flags rejected.
- `ci-test`: deterministic fixture config; network access optional depending on suite.

---

## 4) Startup validation behavior and failure policy

## 4.1 Validation stages

1. parse raw env vars
2. coerce and validate schema types/enums/formats
3. enforce surface-specific required/optional/forbidden rules
4. enforce cross-field invariants
   - e.g., if `ENABLE_WALLETCONNECT=true`, then `WALLETCONNECT_PROJECT_ID` must exist
5. produce final immutable config object

## 4.2 Failure policy

On `required.hard` failure:
- startup **fails closed** (non-zero exit)
- redacted structured error emitted
- no server listener starts

On `required.soft` failure:
- startup enters explicit `degradedMode=true`
- degraded capabilities listed in logs + health endpoint
- optionally blocked in production if `DEGRADED_MODE_ALLOWED=false`

On `optional` missing:
- default applied + warning metric emitted

On `forbidden` present:
- startup fails in staging/prod; warns in local if configured

## 4.3 Health exposure

`/health/config` (internal/admin only) should expose:
- config schema version
- degraded mode state
- missing optional vars summary
- never expose secret values

---

## 5) Secrets boundary and non-secret config separation

## 5.1 Secret classes

Server secrets (never to client bundle):
- private RPC/API keys
- Supabase service role key
- signing/private keys
- telemetry ingest tokens with write scope

Public non-secret config (client-safe):
- public chain IDs
- public RPC endpoints if intended
- feature flags explicitly marked public
- app branding/version metadata

## 5.2 Separation rules

- any `NEXT_PUBLIC_*` / public-prefixed variable must pass explicit allowlist.
- server loader rejects accidental exposure of known secret keys in public namespace.
- client loader only reads from generated `publicConfig` artifact, not process env directly.

## 5.3 Redaction policy

- logs and errors must redact by pattern and allowlist (`*_KEY`, `*_SECRET`, `*_TOKEN`, etc.)
- config dumps must include redacted placeholders, never raw values

---

## 6) Runtime config loader behavior

- load once at startup, freeze config object
- no mutable global env reads after bootstrap
- surface-specific typed accessors:
  - `config.wallet`, `config.data`, `config.contracts`, `config.telemetry`
- support hot-reload only for explicitly reloadable non-secret config domains (e.g., feature flags)

Reload policy:
- secret changes require process restart
- manifest/version changes follow controlled reload strategy with checksum verification

---

## 7) Cross-package consumption contract

All shared packages consume config via typed interface contracts, not direct env reads:

- `contract-client` gets `contracts/chain` config slice
- `wallet-connector` gets `wallet/chains/public` slice
- `data-access` gets `provider/fallback` slice
- `chart-kit` gets display/perf policy slice (non-secret)

This prevents config schema drift across packages.

---

## 8) Test strategy

## 8.1 Schema tests

- valid fixture per surface/profile
- invalid/missing required.hard cases fail deterministically
- forbidden var cases fail in staging/prod fixtures

## 8.2 Boundary tests

- ensure secret variables never appear in client loader output
- ensure redaction on all known secret patterns

## 8.3 Startup behavior tests

- hard-fail startup path tests (exit code + structured error)
- degraded mode startup tests
- health/config reporting tests

## 8.4 Regression tests

- snapshot canonical config outputs by schema version
- compatibility tests when adding/removing vars

---

## 9) Versioning and migration

- schema version: `runtime-config/v{major}`
- additive optional vars: minor migration notes
- required var changes: major schema bump with migration checklist

Migration support:
- deprecation warnings for renamed vars
- temporary alias map with expiry version

---

## 10) Adoption plan

Phase 1:
- implement shared schema + loaders
- wire one canary surface (`markets`) to shared loader

Phase 2:
- migrate `townhall`, `fao`, `landing`
- remove direct `process.env` access from app/runtime code paths

Phase 3:
- enforce lint/CI rule: no raw env access outside `runtime-config`
- add predeploy config validation gate in CI/CD

---

## 11) Acceptance mapping

This plan satisfies T629 acceptance by defining:

- **Required/optional taxonomy by surface**: explicit var classes and per-surface/profile expectations.
- **Startup validation behavior + failure policy**: strict fail-closed rules, degraded mode handling, and health exposure.
- **Secrets vs non-secret separation**: explicit boundary rules, public allowlists, and redaction policy.
