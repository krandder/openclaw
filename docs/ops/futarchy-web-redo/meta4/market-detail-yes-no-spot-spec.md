# WEBREDO-M4-03 — Market Detail YES/NO + Spot Panel Spec

Task: T673  
Parent: T599 (META-4)  
Status: Execution-ready  
Date: 2026-03-03  
Owner: coder

## 1) Objective

Define a market detail surface that presents:
- a YES panel,
- a NO panel,
- spot context panel,
with deterministic panel state behavior and strict consistency to quote-engine outputs.

Goals:
- remove ambiguity between displayed prices and executable quotes,
- preserve user trust under stale/degraded data conditions,
- make panel interactions deterministic across desktop/mobile.

Non-goals:
- redesigning order execution backend,
- replacing quote engine internals,
- introducing new market primitives.

---

## 2) Panel state model and interaction rules (required)

### 2.1 Canonical panel states

Each YES/NO panel exposes a shared state envelope:
- `READY`
- `LOADING`
- `STALE`
- `DEGRADED`
- `UNAVAILABLE`
- `EXECUTION_BLOCKED`

Spot context panel exposes:
- `SPOT_READY`
- `SPOT_STALE`
- `SPOT_DEGRADED`
- `SPOT_UNAVAILABLE`

### 2.2 State transition rules

- `LOADING -> READY` when fresh market + quote context is available.
- `READY -> STALE` when freshness threshold exceeded.
- `READY/STALE -> DEGRADED` when dependency health crosses degraded threshold.
- Any state -> `UNAVAILABLE` when dependency hard-fails.
- `READY/STALE/DEGRADED -> EXECUTION_BLOCKED` when quote validity fails preflight.
- `EXECUTION_BLOCKED -> READY|STALE` after successful revalidation.

All transitions must be idempotent and driven by normalized data timestamps and health signals.

### 2.3 Interaction contract by panel state

#### READY
- Show actionable YES/NO controls.
- Show latest quote timestamp and spread context.
- Allow open trade intent flow.

#### STALE
- Keep panels visible but tag values as stale.
- Require explicit refresh action before submit.
- Disable one-click execute paths.

#### DEGRADED
- Show warning banner with deterministic reason key.
- Allow read-only exploration.
- Writes allowed only if quote engine returns verifiable quote and risk check passes.

#### UNAVAILABLE
- Hide action controls.
- Show fallback explanation and retry CTA.
- Keep historical context visible when safe.

#### EXECUTION_BLOCKED
- Explain exact blocking reason (invalid quote, mismatch, dependency issue).
- Offer remediations: re-quote, switch panel side, retry after cooldown.

### 2.4 Cross-panel interaction rules

- YES and NO panels must share timestamp basis for quote context.
- Selecting YES updates NO context hints and vice versa (no hidden coupling).
- Spot context panel is never treated as executable quote source.
- If YES quote is unavailable but NO quote is available, show asymmetry explicitly.

### 2.5 Input and UX constraints

- Numeric input precision constrained by market token decimals and min tick.
- Editing size invalidates cached quote context.
- Panel action CTA labels must encode side and state (`Buy YES`, `Sell NO`, `Refresh Quote`).

---

## 3) Stale/degraded data behavior (required)

### 3.1 Freshness policy

Fields:
- `quoteAgeMs`
- `bookAgeMs`
- `spotAgeMs`

Thresholds:
- Fresh: `<= 15s`
- Stale: `>15s && <=60s`
- Degraded: `>60s` or dependency degraded
- Unavailable: no usable sample

### 3.2 Stale behavior

When stale:
- retain displayed values with stale badge,
- block implicit execution,
- require explicit user refresh acknowledgement.

### 3.3 Degraded behavior

When degraded:
- show deterministic degraded reason (`RPC_DEGRADED`, `SUBGRAPH_LAG`, `QUOTER_TIMEOUT`),
- elevate warning severity,
- reduce optimistic UI assumptions (no auto-success language),
- show operator incident reference when available.

### 3.4 Unavailable behavior

When unavailable:
- panels remain visible but clearly non-actionable,
- show fallback data source metadata if fallback is used,
- provide a retry cadence (5s -> 10s -> 20s with jitter).

### 3.5 Recovery behavior

- Require two consecutive healthy checks to clear degraded banner.
- Preserve user-entered amount/side during recovery.
- Recompute quote immediately after dependency recovery.

---

## 4) Consistency requirements vs quote engine outputs (required)

### 4.1 Consistency contract

For every displayed executable number in YES/NO panels:
- source must be traceable to quote-engine response ID,
- displayed precision must match canonical rounding rules,
- min-received/slippage text must match quote payload semantics.

### 4.2 Data fields requiring strict alignment

Must match quote-engine output fields exactly (post-formatting rules):
- `price`
- `estimatedOutput`
- `minReceived`
- `feeBreakdown`
- `slippageBps`
- `quoteExpiry`

### 4.3 Drift detection

UI must run drift checks before enabling submit:
- quote expired (`now > quoteExpiry`),
- displayed params differ from current intent,
- side mismatch (YES/NO) between panel and quote,
- market version mismatch.

If any drift check fails: transition to `EXECUTION_BLOCKED`.

Fail-closed consistency rule:
- if quote engine response lacks required executable fields (`estimatedOutput|minReceived|quoteExpiry|slippageBps`), panel must remain non-actionable and enter `EXECUTION_BLOCKED` with reason `QUOTE_SCHEMA_INCOMPLETE`.

### 4.4 Formatting invariants

- No hidden rounding that changes economic meaning.
- Rounding direction documented:
  - displayed output rounds down for safety,
  - displayed cost rounds up where user pays.
- Tooltip must reveal raw precision when truncated.

### 4.5 Auditability hooks

For every quote render:
- store `quoteRequestId`, `quoteResponseId`, `renderedAt`, `panelSide`, `inputSize`.
- include IDs in error reports and operator diagnostics.

---

## 5) Error taxonomy and user messaging

Error categories:
- `QUOTE_TIMEOUT`
- `QUOTE_INVALID`
- `DEPENDENCY_DEGRADED`
- `DEPENDENCY_UNAVAILABLE`
- `INPUT_OUT_OF_RANGE`
- `CONSISTENCY_CHECK_FAILED`

Messaging rules:
- concise summary + actionable next step,
- no blame language,
- avoid false certainty during degraded states.

---

## 6) Accessibility and responsive behavior

- Keyboard navigation between YES/NO/spot sections.
- State changes announced via ARIA live region.
- Warning states not color-only; icon + text required.
- Mobile layout keeps YES/NO panels stack order deterministic.
- Touch targets minimum 44x44 CSS px.

---

## 7) Validation scenarios

1. Normal healthy path:
   - YES/NO/spot ready, quotes fresh, submit enabled.
2. Stale quote path:
   - stale badge, submit blocked until refresh.
3. Degraded dependency path:
   - degraded warning visible, conditional action gating.
4. Quote drift path:
   - execution blocked with explicit mismatch reason.
5. Recovery path:
   - degraded -> healthy after consecutive checks and re-quote.

---

## 8) Acceptance mapping

- **Panel state model and interaction rules** → Section 2 defines canonical states, transitions, and interaction contract.
- **Stale/degraded data behavior** → Section 3 defines freshness thresholds, stale/degraded/unavailable behavior, and recovery.
- **Consistency requirements vs quote engine outputs** → Section 4 defines strict field alignment, drift checks, and formatting invariants.
