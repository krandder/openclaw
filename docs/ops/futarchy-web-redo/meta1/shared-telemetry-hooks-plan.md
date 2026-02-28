# WEBREDO-M1-12 — Shared Telemetry Hooks Plan (Events, Traces, Tx Funnel)

Date: 2026-02-28 UTC  
Task: T632  
Parent: T596 (META-1)  
Reviewer: hermes

## Objective

Define a single telemetry contract used by all Futarchy Web Redo apps (`landing`, `townhall`, `markets`, `fao`) so launch decisions are based on consistent, privacy-safe, and debuggable observability.

This plan standardizes:

- canonical product event schema and naming,
- trace/span propagation for cross-service diagnosis,
- transaction funnel instrumentation,
- redaction and consent controls,
- KPI mapping for launch gates and canary progression.

---

## 1) Shared hook strategy and package boundary

**Shared package target:** `packages/telemetry`

### 1.1 Modules

- `src/events/`
  - event envelope types and schema validators
  - emit helpers (`emitEvent`, `emitErrorEvent`, `emitExposureEvent`)
- `src/traces/`
  - `startIntentTrace`, span helpers, propagation wrappers
- `src/funnel/`
  - transaction stage emitters + transition guard (`emitFunnelStage`)
- `src/privacy/`
  - field allowlists, denylist scrubbing, pseudonymization helpers
- `src/context/`
  - session/request/wallet/chain enrichment
- `src/sinks/`
  - sink adapters (analytics, logs, tracing backend)
- `src/testing/`
  - fixtures, schema contract tests, redaction tests

### 1.2 Enforcement rule

App feature code must not call vendor analytics SDKs directly. All telemetry leaves app code only through shared hooks.

---

## 2) Canonical event schema

## 2.1 Required event envelope

```json
{
  "event_name": "tx.submit.success",
  "event_version": "1.0.0",
  "emitted_at": "2026-02-28T22:00:00Z",
  "surface": "markets",
  "environment": "prod",
  "session_id": "sess_...",
  "request_id": "req_...",
  "trace_id": "...",
  "span_id": "...",
  "intent_id": "intent_...",
  "user_ref": "u_...",
  "wallet_mode": "eoa",
  "chain_id": 8453,
  "app_version": "markets@1.12.0",
  "flag_snapshot": {
    "txKernelV2": "on"
  },
  "properties": {}
}
```

## 2.2 Field rules

- `event_version` follows semver; breaking schema changes require major bump.
- `user_ref` is pseudonymous (salted hash), never raw wallet/email.
- `properties` must be schema-typed per `event_name`; unknown fields rejected.
- `flag_snapshot` stores evaluated variant names/values for experiment debugging.

## 2.3 Event classes

- **Lifecycle**: user/system milestones (`wallet.connection.success`)
- **Error**: normalized failures (`tx.submit.failure` + `error_code`)
- **Performance**: latency/retry/resource metrics (`chart.render.complete`)
- **Exposure**: feature flag and experiment assignment (`feature.exposure.assigned`)

---

## 3) Naming conventions (canonical)

## 3.1 Pattern

`<domain>.<entity>.<action>[.<result>]`

Examples:

- `wallet.connection.start`
- `wallet.connection.success`
- `wallet.connection.failure`
- `tx.intent.created`
- `tx.simulation.failure`
- `proposal.publish.success`
- `market.chart.viewport_changed`

## 3.2 Conventions

- lowercase dot notation only.
- verbs are explicit (`start`, `submit`, `confirm`, `reconcile`) rather than generic (`click`, `update`) for critical flows.
- terminal outcomes use `.success` / `.failure` for launch-critical actions.
- avoid UI-only noisy names in canonical schema (e.g., `button_clicked`).

---

## 4) Trace model (events + spans)

## 4.1 Trace lifecycle

- Create `trace_id` at intent boundary (user action or system trigger).
- Propagate across frontend -> API -> worker/indexer boundaries when available.
- Attach `trace_id` and active `span_id` to every event emitted inside the flow.

## 4.2 Required span hierarchy for write/tx paths

- `tx.intent`
  - `tx.precheck`
  - `tx.simulation`
  - `tx.approval`
  - `tx.submit`
  - `tx.confirm`
  - `tx.reconcile`

## 4.3 Required span attributes

- `intent_id`, `idempotency_key`, `attempt`, `retry_count`
- `domain`, `action`, `chain_id`, `wallet_mode`
- `timeout_ms`, `error_code` (if failed)

## 4.4 Sampling

- 100% capture for failures and launch-critical write paths.
- Configurable sampling for high-volume read/UI traces.
- Preserve sample-rate metadata to support weighted analysis.

---

## 5) Transaction funnel observability contract

## 5.1 Canonical stage list

1. `intent_created`
2. `precheck_passed`
3. `simulation_passed`
4. `approval_required`
5. `approval_confirmed`
6. `submit_started`
7. `submitted`
8. `confirmed_onchain`
9. `reconciled`

## 5.2 Explicit drop-off/termination stages

- `dropped_precheck`
- `dropped_simulation`
- `dropped_approval`
- `dropped_submit`
- `dropped_confirmation`
- `dropped_reconciliation`
- `aborted_user_rejected`

## 5.3 Funnel dimensions (required)

- `surface`, `chain_id`, `wallet_mode`, `connector`
- `app_version`, `flag_snapshot`
- `market_type` (where applicable)

## 5.4 Integrity invariants

- stage order is monotonic (no backward transitions).
- impossible transitions are rejected at emitter-level.
- duplicate stage emits include idempotency marker and are deduped downstream.

---

## 6) Privacy, redaction, and consent policy

## 6.1 Hard-deny capture list (never emit)

- private keys, seed phrases, auth tokens, signatures (raw bytes)
- names, emails, phone numbers, free-text PII
- full wallet addresses in analytics sinks
- raw RPC payloads containing secrets

## 6.2 Conditional capture policy

- wallet/account identifiers -> `user_ref` (salted hash)
- transaction hash allowed for operational debugging
- provider error blobs reduced to normalized fields: `error_code`, `error_family`, `error_hint`

## 6.3 Redaction pipeline (hook-level)

1. Schema allowlist gate per `event_name`
2. Key-pattern scrub (`*token*`, `*secret*`, `*key*`, `signature`, etc.)
3. Value sanitizer for long blobs/hex payloads
4. Payload size cap + truncation marker (`payload_truncated=true`)

## 6.4 Consent and region controls

- non-essential analytics respect consent state.
- region policy can disable optional tracking classes.
- operational safety events remain enabled for reliability/SRE use, with minimal payload.

---

## 7) Dashboard KPI mapping and launch gates

Dashboards should be defined directly from canonical events/funnel stages so launch reviews are reproducible.

## 7.1 Dashboard A — Wallet/Session Reliability

Mapped events:

- `wallet.connection.start|success|failure`
- `wallet.chain_switch.start|success|failure`
- `auth.session.refresh.success|failure`

KPIs:

- wallet connect success rate
- chain mismatch resolution rate
- connect latency p50/p95
- session refresh failure rate

## 7.2 Dashboard B — Tx Funnel Health (primary launch gate)

Mapped stages/events:

- funnel stages in Section 5
- `tx.submit.failure`, `tx.confirmation.timeout`, `tx.reconcile.failure`

KPIs:

- stage-to-stage conversion rates (1→9)
- approval drop-off rate
- submit failure rate
- confirmation timeout rate
- reconciliation lag p50/p95

## 7.3 Dashboard C — UX/Data Performance

Mapped events:

- `market.chart.render.complete`
- `data.fetch.success|failure`
- `ui.error_banner.shown`

KPIs:

- chart render latency p50/p95
- stale/degraded data exposure rate
- user-visible error banner frequency

## 7.4 Dashboard D — Safe / Multisig Operations

Mapped events:

- `safe.tx.queued`, `safe.tx.executed`, `safe.tx.timeout`

KPIs:

- pending execution duration p50/p95
- safe timeout rate
- safe execution completion rate

## 7.5 Launch gate defaults (for canary progression)

- tx `submitted -> confirmed_onchain` success >= 97%
- confirmation timeout rate < 1.5%
- wallet connect success >= 98%
- no sustained critical error burst for 30 minutes

Thresholds are default baselines; final values are owned by product + ops SLO review.

---

## 8) Error taxonomy alignment

All failure-class events include normalized taxonomy fields:

- `error_code` (e.g., `USER_REJECTED`, `CHAIN_MISMATCH`, `SIMULATION_REVERT`, `CONFIRMATION_TIMEOUT`)
- `error_family` (`user`, `network`, `chain`, `indexer`, `system`)
- `recoverability` (`retryable`, `non_retryable`, `user_action_required`)

This keeps dashboards, alerts, and incident triage consistent across apps.

---

## 9) Validation and test strategy

- **Schema contract tests**: validate envelope + per-event property schema.
- **Privacy tests**: fixture-based checks for denylist and scrub logic.
- **Funnel integrity tests**: ordering + transition guard checks.
- **Trace propagation tests**: verify `trace_id` continuity through async boundaries.
- **Golden payload snapshots**: lock canonical event shape for regression detection.

---

## 10) Rollout plan

1. Instrument wallet + tx write path first (highest launch risk).
2. Add market data/chart and proposal lifecycle instrumentation.
3. Enable lint/CI rule banning direct analytics SDK use in feature packages.
4. Run staging replay to validate KPI parity before production rollout.

---

## 11) Acceptance mapping (T632)

- **Canonical event schema and naming conventions**: Sections 2–3 define the envelope, field constraints, and naming standard.
- **Privacy/redaction rules**: Section 6 defines denylist, pseudonymization, scrubbing, and consent handling.
- **Dashboard KPI mapping for launch gates**: Section 7 provides dashboard-to-event mapping and explicit canary gate metrics.
