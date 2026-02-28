# WEBREDO-M1-12 — Shared Telemetry Hooks (Events/Traces/Tx Funnel) Plan

Date: 2026-02-26  
Task: T632  
Parent: T596 (META-1)

## Objective

Define a shared telemetry hook strategy across all Futarchy apps (`landing`, `townhall`, `markets`, `fao`) to provide:

- canonical product event tracking,
- distributed traces for critical flows,
- transaction funnel observability for launch-readiness gates,
- privacy-safe data collection and redaction.

---

## 1) Shared package boundary

Target package: `packages/telemetry`

Modules:

- `src/events/`
  - event schema types, validators, emitters
- `src/traces/`
  - trace/span helpers (frontend + server)
- `src/funnel/`
  - tx funnel stage hooks and outcome aggregation
- `src/privacy/`
  - redaction, field allowlist, consent enforcement
- `src/context/`
  - request/session/wallet/surface context enrichers
- `src/testing/`
  - schema fixtures, sink mocks, redaction tests

App rule:
- no direct vendor SDK emission in feature code; all telemetry goes through shared hooks.

---

## 2) Canonical event schema + naming conventions

## 2.1 Event envelope (required)

Every event includes:

- `eventName` (canonical, namespaced)
- `eventVersion` (semver-ish string, e.g., `1.0`)
- `timestamp`
- `surface` (`landing|townhall|markets|fao|shared`)
- `environment` (`local|staging|prod`)
- `sessionId`
- `requestId` (if available)
- `chainId` (if applicable)
- `walletMode` (`eoa|safe|walletconnect|none`)
- `userRef` (pseudonymous stable hash, never raw wallet/email)
- `properties` (event-specific typed payload)

## 2.2 Naming convention

Pattern:

`<domain>.<entity>.<action>[.<result>]`

Examples:

- `wallet.connection.start`
- `wallet.connection.success`
- `wallet.connection.failure`
- `tx.intent.created`
- `tx.approval.submitted`
- `tx.confirmation.timeout`
- `market.chart.viewport_changed`
- `proposal.publish.success`

Rules:
- lowercase snake-less dot notation
- explicit success/failure end-state events for critical actions
- no ambiguous names like `button_clicked` in production schema

## 2.3 Event classes

- lifecycle events (connect, create, submit, confirm)
- error events (normalized taxonomy code attached)
- performance events (duration, retries, queue lag)
- exposure events (feature flags/variant assignment)

---

## 3) Trace model and propagation

Trace IDs:
- generated at action intent boundary
- propagated across frontend->api->worker boundaries when possible

Required span hierarchy for tx flow:

- `tx.intent`
  - `tx.precheck`
  - `tx.simulation`
  - `tx.approval`
  - `tx.submit`
  - `tx.confirm`
  - `tx.reconcile`

Trace attributes:
- `intentId`, `idempotencyKey`
- `domain`, `action`, `chainId`, `walletMode`
- `attempt`, `retryCount`, `timeoutMs`
- `errorCode` if failed

Sampling policy:
- 100% for failed tx flows and high-risk write actions
- configurable sampling for high-volume read/UI events

---

## 4) Transaction funnel observability model

Canonical funnel stages:

1. `intent_created`
2. `precheck_passed`
3. `simulation_passed`
4. `approval_required`
5. `approval_confirmed`
6. `submit_started`
7. `submitted`
8. `confirmed_onchain`
9. `reconciled`

Drop-off stage events (must be explicit):
- `dropped_precheck`
- `dropped_simulation`
- `dropped_approval`
- `dropped_submit`
- `dropped_confirmation`
- `dropped_reconciliation`

Funnel dimensions:
- surface, chainId, walletMode, connector, featureFlagSnapshot, appVersion

---

## 5) Privacy and redaction rules

## 5.1 Never capture (hard deny)

- private keys, seed phrases, signatures raw bytes
- raw email/phone/name/PII
- full wallet addresses in raw form for analytics sinks (store pseudonymous hash only, unless explicit security/audit sink with strict controls)
- full query params containing secrets

## 5.2 Conditional capture (redacted/hashed)

- wallet/account identifiers -> salted hash (`userRef`)
- tx hash -> allowed (non-secret), but avoid linkage to personal identifiers
- error payloads -> strip raw provider blobs; keep normalized code + short diagnostics

## 5.3 Redaction pipeline

- schema allowlist of permitted properties per event
- automatic key-pattern scrubbing (`*secret*`, `*token*`, `*key*`, `signature`, etc.)
- max payload size limits with truncation markers

## 5.4 Consent and regional controls

- telemetry mode respects consent flags where required
- disable or reduce non-essential analytics by region/profile when policy dictates

---

## 6) Dashboard KPI mapping (launch gates)

## 6.1 Launch gate dashboards (must-have)

### A) Wallet/connect reliability

KPIs:
- connect success rate
- chain mismatch correction success rate
- connect median latency
- request-pending error rate

### B) Tx funnel health

KPIs:
- stage conversion rates (1->9)
- approval drop-off rate
- submit failure rate
- confirmation timeout rate
- reconciliation lag p50/p95

### C) Data and UX responsiveness

KPIs:
- chart render/update latency p50/p95
- stale/degraded data exposure rate
- UI error banner frequency

### D) Safe-specific operational view

KPIs:
- safe pending execution duration p50/p95
- safe indexing timeout rate
- safe execution completion rate

## 6.2 Gate thresholds (example defaults)

Pre-launch canary progression requires:
- tx submit->confirm success >= 97%
- confirmation timeout < 1.5%
- wallet connect success >= 98%
- no sustained critical error code > threshold over 30m window

(Exact thresholds refined with product/ops SLO owners.)

---

## 7) Error taxonomy integration

Telemetry error events must include normalized code aligned with shared taxonomy:

- `USER_REJECTED`
- `CHAIN_MISMATCH`
- `RPC_UNAVAILABLE`
- `SIMULATION_REVERT`
- `ONCHAIN_REVERT`
- `CONFIRMATION_TIMEOUT`
- `INDEXING_LAG`
- `SAFE_PENDING`
- `SAFE_TIMEOUT`

This enables consistent dashboards and alerting across apps.

---

## 8) Alerting and incident hooks

Alert classes:
- funnel conversion degradation alerts
- timeout spike alerts
- high-severity error code burst alerts
- telemetry ingestion failure alerts

Incident linking:
- alerts include `eventName`, `surface`, `chainId`, `featureFlagSnapshot`, trace examples
- incident IDs can be attached to subsequent recovery telemetry for correlation

---

## 9) Test and validation strategy

## 9.1 Schema contract tests

- each canonical event has fixture + validator tests
- unknown/disallowed properties rejected
- event version compatibility tests

## 9.2 Privacy/redaction tests

- secret/PII fixtures ensure redaction pipeline strips forbidden fields
- payload size truncation tests

## 9.3 Funnel integrity tests

- stage ordering checks
- no impossible transitions (e.g., reconciled without submitted)
- replay/idempotency ensures duplicate events are deduplicated or marked

## 9.4 Trace propagation tests

- ensure trace IDs persist across async boundaries where instrumentation is available

---

## 10) Adoption strategy

Phase 1:
- instrument tx funnel + wallet flows first (highest risk)

Phase 2:
- add chart/data performance and proposal lifecycle events

Phase 3:
- enforce telemetry hook usage lint rule and remove direct vendor calls from app code

---

## 11) Acceptance mapping

This plan satisfies T632 acceptance by defining:

- **Canonical event schema + naming conventions**: standardized envelope, namespace, versioning, and examples.
- **Privacy/redaction rules**: explicit denylist, hashing/redaction pipeline, consent-aware behavior.
- **Dashboard KPI mapping for launch gates**: required dashboards, KPI set, and gate-oriented thresholds.
