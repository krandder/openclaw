# WEBREDO-M1-12 — Shared Telemetry Hooks Plan (Events + Traces + Tx Funnel)

Status: execution-ready  
Task: T632  
Parent: T596 (META-1)  
Reviewer: hermes  
Related: M1-05 tx orchestration state machine, M1-08 data-access layer, M1-09 env/runtime config, M1-10 feature flags

## 1) Purpose

Define one shared telemetry contract for all Futarchy web surfaces so that:
- product analytics events are consistent and comparable
- distributed traces are joinable across browser/server boundaries
- transaction funnel health is measurable from intent to terminal outcome
- privacy controls are enforceable at emit time (not only downstream)
- launch gates can rely on concrete dashboard KPIs

Applies to:
- `apps/landing`
- `apps/townhall`
- `apps/fao`
- `apps/markets`
- shared packages (`wallet`, `tx-orchestrator`, `contracts-client`, `data-access`)

Non-goal:
- selecting a telemetry vendor; this document defines a vendor-neutral contract.

## 1.1 Review-closure checklist (Round 1 feedback)

This document is the required deliverable at:
- `docs/ops/futarchy-web-redo/meta1/shared-telemetry-hooks-plan.md`

Acceptance criteria coverage:
- Canonical event schema + naming conventions: §§3–5
- Privacy/redaction rules: §7 (+ CI checks in §9)
- Dashboard KPI mapping for launch gates: §8 (+ release gating in §9)

## 2) Package and hook strategy

Create `packages/telemetry` with strict shared interfaces.

### 2.1 Modules

- `hooks/events/`
  - `useTelemetryEvent(domain)`
  - domain event builders (`landing`, `governance`, `fao`, `markets`, `wallet`, `tx`)
- `hooks/traces/`
  - `startSpan()`, `withSpan()`, `addSpanEvent()`, `setSpanStatus()`, `linkSpan()`
  - W3C trace-context extract/inject helpers
- `hooks/tx-funnel/`
  - `emitTxFunnelStage()`
  - adapter from M1-05 state machine transitions
- `privacy/`
  - schema validation + allowlist policy
  - redaction/tokenization transforms by data class and sink
- `transport/`
  - browser batching (retry + backpressure + drop metrics)
  - server ingest client (auth, timeout, circuit breaker)
- `registry/`
  - canonical event and span registries
  - eventVersion and schema linkage

### 2.2 Enforcement rule

Applications must emit telemetry **only** through `packages/telemetry`.  
Direct ad hoc SDK calls are disallowed and CI-blocked by lint rule.

## 3) Canonical telemetry schema (normative)

All records (product events, tx funnel events, trace spans) must satisfy a shared envelope.

```ts
type EventKind = 'product_event' | 'tx_funnel_event' | 'trace_span'
type Surface = 'landing' | 'townhall' | 'fao' | 'markets' | 'shared_pkg'
type Env = 'local' | 'preview' | 'staging' | 'prod'
type ResultStatus = 'ok' | 'error' | 'cancelled' | 'timeout' | 'unknown'

type TelemetryEnvelope<TPayload extends object = Record<string, unknown>> = {
  // identity
  event_name: string                      // regex in §4
  event_version: number                   // integer >= 1
  event_kind: EventKind

  // timing + release
  occurred_at: string                     // ISO-8601 UTC
  emitted_at_ms: number                   // unix ms
  environment: Env
  release_id: string                      // immutable CI release id
  surface: Surface

  // correlation
  session_id: string                      // UUIDv7/ULID
  trace_id?: string                       // required for tx + server-coupled flows
  span_id?: string                        // required when event_kind=trace_span
  parent_span_id?: string
  operation_id?: string                   // user intent / tx operation
  idempotency_key?: string
  correlation_id?: string

  // actor
  actor: {
    connection_type: 'anonymous' | 'wallet_connected' | 'safe_connected'
    wallet_ref?: string                   // tokenized ref (analytics sink)
    chain_id?: number
  }

  // domain context + result
  context: {
    route_key?: string
    proposal_id?: string
    market_id?: string
    action_type?: string
    connector_type?: string
    [k: string]: unknown
  }
  result?: {
    status: ResultStatus
    error_code?: string                   // stable machine code
    retryable?: boolean
  }

  // common metrics
  metrics?: {
    duration_ms?: number
    attempt?: number
    queue_delay_ms?: number
    ingest_lag_ms?: number
  }

  // event-specific payload
  payload: TPayload
}
```

Validation requirements:
- local schema validation runs before transport.
- invalid payloads are dropped and increment internal metric `telemetry_payload_rejected_total`.
- a diagnostic event `telemetry_payload_rejected` is emitted with scrubbed validator errors (no raw payload dump).

## 4) Naming conventions (canonical)

### 4.1 Event name regex

`^[a-z][a-z0-9]*(?:_[a-z0-9]+){2,}$`

Required base format:
- `<domain>_<object>_<action>`

Allowed terminal suffixes:
- `_started`, `_succeeded`, `_failed`, `_cancelled`, `_timeout`, `_viewed`, `_clicked`

Examples:
- `landing_destination_card_clicked`
- `governance_proposal_publish_started`
- `governance_proposal_publish_failed`
- `wallet_chain_switch_failed`
- `tx_funnel_stage_changed`

Rules:
- lowercase snake_case only
- no dynamic values in event names
- no semantic overloading (one meaning per name)
- breaking payload semantics => increment `event_version`

### 4.2 Trace naming

Span names use operation style:
- `ui.route.render`
- `ui.action.submit`
- `tx.preflight.simulate`
- `tx.submit.broadcast`
- `tx.confirm.watch`
- `data.adapter.fetch`

Span attributes must use snake_case keys and stable enum values.

### 4.3 Canonical dimension keys (for dashboards + joins)

Every emitted product event and tx funnel event must include these stable dimensions in the envelope/context so KPI queries are portable across vendors:
- `environment`
- `surface`
- `release_id`
- `chain_id` (when chain-aware flow)
- `connector_type` (when wallet interaction exists)
- `action_type` (for tx/governance/market actions)
- `result.status` (for outcome slices)

Dimensions that are optional in the schema but absent for a given flow must be emitted as explicit `null` (not omitted) in warehouse exports to prevent query drift.

## 5) Required event registry (minimum)

### 5.1 Surface events

`landing` minimum:
- `landing_page_viewed`
- `landing_destination_card_clicked`
- `landing_system_status_banner_viewed`
- `landing_system_status_details_opened`

`townhall` minimum:
- `governance_proposal_list_viewed`
- `governance_proposal_detail_viewed`
- `governance_proposal_create_started`
- `governance_proposal_create_submitted`
- `governance_bond_bid_submit_started`
- `governance_bond_bid_submit_failed`

`fao` minimum:
- `fao_dashboard_viewed`
- `fao_quote_requested`
- `fao_quote_guardrail_blocked`
- `fao_trade_submit_started`
- `fao_trade_submit_succeeded`

`markets` minimum:
- `markets_list_viewed`
- `markets_detail_viewed`
- `markets_quote_requested`
- `markets_trade_submit_started`
- `markets_trade_submit_succeeded`
- `markets_reconcile_mismatch_detected`

Shared events:
- `wallet_connected`
- `wallet_connection_failed`
- `wallet_chain_switch_started`
- `wallet_chain_switch_failed`
- `error_ui_presented`

### 5.2 Tx funnel canonical stages

Stages emitted from M1-05 state transitions only (no ad hoc UI timers):
1. `intent_created`
2. `preflight_started`
3. `preflight_passed`
4. `approval_required` (optional)
5. `approval_submitted` (optional)
6. `approval_confirmed` (optional)
7. `submit_started`
8. `hash_observed`
9. `confirming`
10. `confirmed`
11. `reconciling`
12. terminal: `succeeded | failed_recoverable | failed_terminal | cancelled | expired`

Required funnel attributes:
- `operation_id`, `idempotency_key`, `action_type`, `connector_type`
- `chain_id`, `account_ref`, `attempt`
- `from_state`, `to_state`, `trigger_event`
- `error_category`, `retryable`, `duration_ms`
- `tx_hash_ref` (tokenized in analytics sink)

## 6) Trace correlation strategy

Mandatory correlation chain:
- UI intent span starts on user action (`ui.action.*`)
- tx/fetch child spans link through `trace_id` + `operation_id`
- server/API spans extract client trace context and preserve parent linkage
- tx funnel events include `trace_id` and `operation_id`

SLO for propagation quality:
- `trace_context_propagation_success_rate >= 98%` on tx paths during canary/launch windows.

## 7) Privacy and redaction policy (normative)

### 7.1 Data classes

- `D0` Public protocol metadata: chain IDs, contract names, route keys (allowed all sinks)
- `D1` Pseudonymous identifiers: wallet addresses, tx hashes, Safe addresses, proposal/market IDs
- `D2` Sensitive technical metadata: IP-derived geo, full UA, provider payload fragments
- `D3` Secrets/PII: private keys, mnemonics, signatures, full auth/session tokens, emails/phones/freeform message text

### 7.2 Redaction and tokenization rules

- D3 is strictly forbidden in all sinks.
- D1 is tokenized in analytics via deterministic HMAC:
  - `token = HMAC_SHA256(env_salt, raw_value)`
- D1 may remain raw only in restricted observability sink.
- D2 must be minimized or hashed; full provider payloads are never attached to client telemetry.
- Freeform text fields are denied by default; allowlist-only with sanitizer.
- Raw error messages from RPC/providers are mapped to stable `error_code`; unsanitized strings are not emitted.

### 7.3 Sink policy matrix

- `analytics` sink:
  - product and funnel analytics
  - tokenized D1 only
- `observability` sink:
  - traces and high-cardinality debugging metadata
  - access-controlled + shorter retention
- `audit` sink (optional):
  - immutable operational records for regulated flows

### 7.4 Retention defaults

- analytics: 13 months (tokenized/aggregated)
- observability traces: 30 days default, 90 days by incident exception
- audit: policy-defined (typically 12+ months)

### 7.5 CI privacy checks

CI must fail if:
- forbidden key patterns appear (`private_key`, `mnemonic`, `seed`, `auth_token`, `signature_raw`, etc.)
- D1 raw identifiers are routed to analytics
- unregistered freeform string payload fields are introduced

## 8) Dashboard KPI mapping and launch gates

Dashboards must map directly to canonical events/stages and provide go/no-go gates.

### 8.1 Global launch gates

G1 Instrumentation completeness
- formula: `required_events_emitted / required_events_expected`
- threshold: `>= 95%` in synthetic suites
- plus: `schema_validation_failures = 0` in canary critical paths

G2 Pipeline health
- `client_drop_rate < 1%`
- `ingest_lag_p95 < 60s`
- `trace_context_propagation_success_rate >= 98%`

G3 Privacy compliance
- `d3_violation_count = 0`
- `analytics_raw_identifier_violations = 0`

G4 Tx funnel reliability
- `intent_to_succeeded_rate` within baseline band per chain/surface
- `(failed_terminal + unknown) / intent_created <= 2%` during canary

### 8.2 KPI formulas (canonical)

- `intent_to_submit_start = count(submit_started) / count(intent_created)`
- `submit_to_hash_success = count(hash_observed) / count(submit_started)`
- `hash_to_confirm_success = count(confirmed) / count(hash_observed)`
- `confirm_to_reconcile_success = count(reconciling) / count(confirmed)`
- `intent_to_success = count(terminal=succeeded) / count(intent_created)`
- latency metrics:
  - `preflight_latency_ms_p50/p95`
  - `submit_latency_ms_p50/p95`
  - `confirm_latency_ms_p50/p95`
  - `end_to_end_latency_ms_p50/p95`

### 8.3 Surface KPI slices

`landing`:
- destination card CTR by source route
- status banner visibility and detail click-through

`townhall`:
- proposal create start → submit conversion
- bond/bid preflight failure code distribution
- governance action terminal outcomes by chain/connector

`fao`:
- quote request → submit conversion
- guardrail block rate by reason code
- phase latency breakdown (preflight/submit/confirm/reconcile)

`markets`:
- quote request volume and submit conversion
- approval-required rate and approval drop-off
- reconcile mismatch incidence and recovery success

### 8.4 Required dashboard views

- exec launch board (G1–G4 + trend)
- funnel diagnostics board (stage drop-offs, errors, latency)
- privacy/compliance board (forbidden field and redaction checks)
- trace health board (span errors, duration heatmaps, propagation gaps)

## 9) CI and release gating

Required checks:
- telemetry schema lint (`event_name` registry + payload schema linkage)
- generated type checks for event builders
- synthetic journey telemetry tests for critical user paths
- privacy scanner over fixture payloads
- canary dashboard query smoke tests (expected non-empty series)

Release policy:
- G1 or G3 failures are hard blockers.
- Repeated G2/G4 failures require release-owner override + incident reference.

## 10) Rollout plan

1. Scaffold `packages/telemetry` with registry, validators, transports.
2. Implement privacy middleware and sink routing policy.
3. Integrate tx funnel adapter with M1-05 transition emitter.
4. Pilot in `apps/markets` behind feature flag.
5. Enable CI telemetry contract checks.
6. Roll out to `townhall`, `fao`, then `landing`.
7. Turn launch gates into production promotion checks.

## 11) Acceptance mapping (T632)

- Canonical event schema + naming conventions:
  - covered in §§3–5 (envelope, regex, naming rules, required registry, tx funnel stages)
- Privacy/redaction rules:
  - covered in §7 (data classes, tokenization, forbidden data, sink/retention policy, CI checks)
- Dashboard KPI mapping for launch gates:
  - covered in §8 (gate thresholds + formulas + app slices + required views), enforced in §9

## 12) Definition of done

T632 is complete when:
- this plan exists at `docs/ops/futarchy-web-redo/meta1/shared-telemetry-hooks-plan.md`
- telemetry envelope and naming rules are explicit and versioned
- privacy/redaction policy is enforceable in code and CI
- launch dashboards and go/no-go KPI gates are fully mapped for all target surfaces

## 13) Per-app implementation checklist (execution aid)

Each app (`landing`, `townhall`, `fao`, `markets`) must complete all items before launch gate review:
- wire `TelemetryProvider` at app shell/root and attach `release_id`, `environment`, `surface`
- replace ad hoc analytics calls with `useTelemetryEvent(<domain>)`
- instrument route view + primary CTA events from §5.1
- instrument all transaction entry points with `operation_id` and funnel stage emitter
- verify trace propagation on at least one happy path and one failure path
- verify privacy middleware blocks forbidden fields and tokenizes D1 for analytics sink
- add synthetic telemetry assertions in CI for top-3 user journeys per app
- confirm dashboard panels return non-empty series in preview and staging

Exit criteria per app:
- `required_events_emitted / required_events_expected >= 95%`
- no raw identifier leakage in analytics
- funnel terminal outcomes visible and sliceable by `chain_id` + `connector_type`

## 14) OpenTelemetry mapping guidance (for traces consistency)

To keep vendor portability while aligning with ecosystem tooling:
- `trace_id`, `span_id`, and `parent_span_id` map directly to W3C/OpenTelemetry IDs
- `event_name` maps to span event name when `event_kind=trace_span`
- envelope `context` keys become span attributes under stable prefixes:
  - `app.surface`, `app.route_key`, `tx.operation_id`, `tx.action_type`, `wallet.connector_type`
- terminal tx outcomes must set span status:
  - `succeeded -> OK`
  - `failed_*`, `cancelled`, `expired`, `timeout` -> ERROR with normalized `error_code`

This mapping is mandatory for tx and data-fetch paths so traces, product events, and funnel records can be joined reliably during incident triage.
