# WEBREDO-M1-09 — Shared Env Validation + Runtime Config Loader Plan

Date: 2026-03-01  
Task: T629 (revision)  
Parent: T596 (META-1)

## Objective

Define one shared runtime-config system for all Futarchy Web Redo surfaces (`landing`, `townhall`, `markets`, `fao`, and server workers/APIs) so that:

- env variables are typed and centrally validated,
- required vs optional behavior is explicit by surface,
- startup fails safely and deterministically when config is invalid,
- secrets never leak into public/client runtime config.

---

## 1) Shared package boundary

Target package: `packages/runtime-config`

### 1.1 Package modules

- `src/schema/common.ts`
  - shared primitives/coercers (`url`, `int`, `bool`, `duration`, `csv`, `json`)
- `src/schema/public.ts`
  - browser-safe/non-secret config schemas
- `src/schema/server.ts`
  - server-only/secret-capable schemas
- `src/schema/packages.ts`
  - shared package knobs (contracts/data/tx/telemetry)
- `src/schema/ci.ts`
  - CI/build/deploy metadata schema
- `src/loader/loadPublicConfig.ts`
- `src/loader/loadServerConfig.ts`
- `src/loader/loadPackagesConfig.ts`
- `src/loader/loadCiConfig.ts`
- `src/validation/diagnostics.ts`
  - structured error/warning contract + redaction

### 1.2 Non-negotiable rules

- Runtime code outside this package must not read `process.env` directly.
- Config loaders return immutable typed objects.
- Only `publicConfig` is allowed to cross server → client boundary.
- Secret-looking keys/values in public namespace are hard validation errors.

---

## 2) Required/optional variable taxonomy by surface

Taxonomy labels:

- `required.hard` → startup must fail if missing/invalid
- `required.soft` → allowed only in explicit degraded mode (never implicit)
- `optional` → may default with warning
- `forbidden` → key must not appear for that surface

## 2.1 Public/browser surface (`publicConfig`)

Applies to: client bundles for `landing`, `townhall`, `markets`, `fao`

`required.hard`

- `NEXT_PUBLIC_APP_ENV` (`local|preview|staging|production`)
- `NEXT_PUBLIC_DEFAULT_CHAIN_ID`
- `NEXT_PUBLIC_SUPPORTED_CHAIN_IDS`
- `NEXT_PUBLIC_MARKETS_BASE_URL`
- `NEXT_PUBLIC_TOWNHALL_BASE_URL`
- `NEXT_PUBLIC_FAO_BASE_URL`

`optional`

- `NEXT_PUBLIC_WALLETCONNECT_PROJECT_ID`
- `NEXT_PUBLIC_SENTRY_DSN`
- `NEXT_PUBLIC_TELEMETRY_SAMPLE_RATE`
- `NEXT_PUBLIC_FEATURE_FLAG_BOOTSTRAP`
- `NEXT_PUBLIC_READONLY_MODE` (default `false`)
- `NEXT_PUBLIC_STATUS_PAGE_URL`

`forbidden`

- secret-capable names in public namespace (e.g., `*_SECRET`, `*_TOKEN`, `*_PRIVATE_KEY`, service-role credentials)

## 2.2 Server surface (`serverConfig`)

Applies to: SSR/API/workers/indexers/jobs across all apps

`required.hard`

- `APP_ENV` (`local|ci|staging|production`)
- `RPC_PRIMARY_URL`
- `CHECKPOINT_API_URL`
- `SUBGRAPH_API_URL`
- `SESSION_ENCRYPTION_KEY`
- `FEATURE_FLAG_PROVIDER_MODE` (`static|remote`)

`required.soft`

- `OTEL_EXPORTER_OTLP_ENDPOINT` (hard in production where tracing is mandatory)

`optional`

- `RPC_FALLBACK_URLS`
- `SUPABASE_URL`
- `SUPABASE_SERVICE_ROLE_KEY`
- `OTEL_EXPORTER_OTLP_HEADERS`
- `SENTRY_AUTH_TOKEN`
- `RATE_LIMIT_REDIS_URL`

`forbidden`

- client-only alias keys that should never drive server behavior (e.g., `NEXT_PUBLIC_*` as authoritative server inputs)

## 2.3 Shared packages surface (`packagesConfig`)

Applies to: shared runtime packages (`contract-client`, `data-access`, `tx-orchestration`, `telemetry-hooks`)

`required.hard`

- `CHAIN_FINALITY_POLICY_JSON`
- `DATA_FRESHNESS_POLICY_JSON`
- `TX_TIMEOUT_MS`

`optional`

- `TX_RETRY_MAX_ATTEMPTS`
- `TX_RETRY_BACKOFF_MS`
- `DATA_ACCESS_FALLBACK_ORDER`
- `CONTRACT_CLIENT_DIAGNOSTICS_LEVEL`

## 2.4 CI/release surface (`ciConfig`)

Applies to: build/deploy/release workflows

`required.hard`

- `CI_APP_NAME`
- `CI_TARGET_ENV`
- `CI_RELEASE_ID`
- `CI_ARTIFACT_DIGEST`
- `CI_CONFIG_SCHEMA_VERSION`

`optional`

- `CI_FREEZE_OVERRIDE` (break-glass, audited)
- `CI_CANARY_PERCENTAGES`
- `CI_POST_DEPLOY_CHECK_TIMEOUT_MS`

## 2.5 Local/test overlay policy

`required.hard`

- `APP_ENV=local`
- at least one valid read path (`RPC_PRIMARY_URL` or approved mock endpoint)

`optional`

- `USE_FIXTURE_DATA`
- `DISABLE_TELEMETRY`
- `MOCK_WALLET`
- `E2E_BASE_URL`

Policy:

- Local can default only keys explicitly marked defaultable.
- Provided values must still pass full schema validation.

---

## 3) Startup validation behavior and failure policy

## 3.1 Deterministic startup flow (all surfaces)

1. Read environment once at process start.
2. Normalize/coerce primitive types.
3. Validate schema presence + type/format/range.
4. Enforce cross-field invariants, e.g.:
   - default chain must be included in supported chains,
   - remote flag mode requires remote endpoint,
   - checksum/version dependencies must match policy.
5. Emit structured diagnostics (machine parseable, redacted).
6. Freeze and export typed config object.

## 3.2 Failure policy by runtime profile

`staging` / `production`

- any `required.hard` failure → hard startup failure (non-zero exit)
- invalid optional value (if present) → hard failure (misconfiguration)
- `forbidden` key present → hard failure
- `required.soft` failure → only allowed with explicit degraded-mode flag and capability downgrade list

`ci`

- any schema/dependency/boundary violation → fail pipeline pre-deploy
- unknown keys in strict mode → fail (drift prevention)

`local`

- `required.hard` missing/invalid → fail with remediation hint
- invalid optional present → fail unless key is explicitly defaultable
- unknown keys → warning by default, fail in strict-local mode

## 3.3 Diagnostic contract

Each validation issue includes:

- `code`: `MISSING_REQUIRED | INVALID_FORMAT | OUT_OF_RANGE | UNKNOWN_VAR | DEPENDENCY_VIOLATION | BOUNDARY_VIOLATION`
- `surface`: `public | server | packages | ci`
- `variable`
- `severity`: `error | warning`
- `message`
- `hint` (actionable fix)

Security rule: never print raw secret values in diagnostics.

---

## 4) Secrets boundary and non-secret config separation

## 4.1 Explicit config split

- `publicConfig` (non-secret, browser-safe, serializable)
- `serverConfig` (server-only, secret-capable)

Boundary invariants:

- client modules may import only `publicConfig` types/values,
- server modules may import both,
- build/lint checks block `serverConfig` imports from client code.

## 4.2 Secret vs non-secret classes

Treat as secret (server-only):

- session/signing/encryption/private keys
- service-role credentials
- DB auth credentials
- privileged API tokens
- telemetry ingest auth headers

Treat as non-secret (public-safe):

- public URLs/endpoints
- chain/network IDs
- release metadata (version/digest)
- non-privileged feature defaults

## 4.3 Enforcement controls

- allowlist-only projection for `publicConfig`
- secret-pattern denylist checks for public namespace
- startup redaction for known secret keys/patterns
- CI guard: no raw env reads outside `packages/runtime-config`
- CODEOWNERS protection on schema/loader files

---

## 5) Integration contract across apps and packages

- App/server entrypoints call `loadServerConfig()` exactly once.
- Client bootstrap calls `loadPublicConfig()` exactly once.
- Shared packages receive typed config slices via constructor/factory injection.
- Tests use loader override helpers for deterministic fixtures.

---

## 6) Rollout and enforcement plan

1. Advisory mode (warnings) for one sprint on non-prod.
2. Enforce hard-fail in CI + staging.
3. Enforce hard-fail in production.
4. Turn on strict unknown-key policy after cleanup.

Operational artifacts:

- generated `.env.example` (non-secret keys)
- generated `.env.secrets.example` (key names only)
- schema version changelog + migration notes
- CI config-drift report

---

## 7) Acceptance mapping (T629)

- **Required/optional taxonomy by surface**: Section 2
- **Startup validation behavior and failure policy**: Section 3
- **Secrets boundary + non-secret separation explicit**: Section 4

Deliverable:

- `docs/ops/futarchy-web-redo/meta1/env-validation-runtime-config-plan.md`
