# T626 — Error Taxonomy and User-Facing Copy Framework

Date: 2026-02-26 UTC  
Parent: T596 (META-1)  
Source plan: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## Purpose

Define a cross-app error framework so all Futarchy surfaces map technical failures to consistent, actionable, and localization-ready user guidance.

Applies to:
- `futarchy.ai`
- `townhall.futarchy.ai`
- `fao.futarchy.ai`
- `markets.futarchy.ai`

---

## 1) Severity classes

Use these classes everywhere (frontend, service logs, incident pipeline):

- **S0 — Critical / Unsafe state**
  - User impact: high risk of harmful or irreversible action without guard
  - UI behavior: block action, force safe fallback/read-only, high-visibility banner
  - Ops behavior: page immediately, incident required

- **S1 — Blocking failure**
  - User impact: core flow cannot complete
  - UI behavior: blocking error state + explicit recovery options
  - Ops behavior: alert and track against SLO

- **S2 — Degraded but recoverable**
  - User impact: partial functionality or delayed data
  - UI behavior: non-blocking warning + retry/refresh path
  - Ops behavior: warning alert and trend monitoring

- **S3 — Minor / cosmetic**
  - User impact: low; task still possible
  - UI behavior: subtle inline message or passive toast
  - Ops behavior: log-only unless rate spike

Severity mapping rule:
- classify by user-impact and reversibility, not by technical source.

---

## 2) Canonical error code format

Code schema:

`<DOMAIN>_<CONTEXT>_<CONDITION>`

Examples:
- `TX_SIGN_REJECTED`
- `TX_SUBMIT_FAILED`
- `WALLET_WRONG_NETWORK`
- `DATA_CANDLES_STALE`
- `DATA_REGISTRY_UNAVAILABLE`
- `AUTH_SESSION_EXPIRED`
- `GOV_PROPOSAL_STATE_CONFLICT`
- `SYS_SERVICE_DEGRADED`

Code requirements:
1. Upper snake case
2. Stable identity (never reuse old code with new meaning)
3. One code = one primary remediation intent
4. Include `severity`, `retryable`, `userActionRequired`, `supportRefRequired`

---

## 3) Canonical cross-app error catalog (baseline)

## 3.1 Wallet / session domain

- `WALLET_NOT_CONNECTED` (S1)
  - Retryable: yes
  - User action: connect wallet
- `WALLET_WRONG_NETWORK` (S1)
  - Retryable: yes
  - User action: switch chain
- `WALLET_PROVIDER_UNAVAILABLE` (S1)
  - Retryable: yes
  - User action: retry or choose different wallet
- `AUTH_SESSION_EXPIRED` (S1)
  - Retryable: yes
  - User action: re-authenticate

## 3.2 Transaction domain

- `TX_QUOTE_UNAVAILABLE` (S1)
- `TX_SLIPPAGE_EXCEEDED` (S1)
- `TX_SIGN_REJECTED` (S2)
- `TX_SUBMIT_FAILED` (S1)
- `TX_PENDING_TIMEOUT` (S2)
- `TX_REVERTED_ONCHAIN` (S1)
- `TX_APPROVAL_REDUNDANT` (S2)

## 3.3 Data domain

- `DATA_REGISTRY_UNAVAILABLE` (S1)
- `DATA_CANDLES_UNAVAILABLE` (S1)
- `DATA_CANDLES_STALE` (S2)
- `DATA_STATE_INCONSISTENT` (S1)
- `DATA_PARTIAL_RESULT` (S2)

## 3.4 Governance / domain-state

- `GOV_PROPOSAL_NOT_FOUND` (S1)
- `GOV_PROPOSAL_STATE_CONFLICT` (S1)
- `GOV_LINK_TARGET_INVALID` (S2)

## 3.5 Platform / ops domain

- `SYS_DEPENDENCY_DEGRADED` (S2)
- `SYS_SERVICE_UNAVAILABLE` (S1)
- `SYS_RATE_LIMITED` (S2)
- `SYS_MAINTENANCE_MODE` (S2)

---

## 4) Copy standards by context

## 4.1 Blocking context (modal/page-state)

When to use:
- S0/S1 and user cannot proceed safely.

Copy requirements:
1. **What happened** (plain language)
2. **What user can do now** (specific action)
3. **What happens if they do nothing** (optional, concise)
4. **Reference ID** when support/escalation may be needed

Template:
- Title: short, user-centered
- Body: max 2 lines plain language
- Action buttons:
  - primary recovery action
  - secondary safe exit action

Example structure (not final legal copy):
- Title: "Can’t submit this transaction"
- Body: "The network response timed out before submission. Your funds were not moved."
- Actions: `Retry`, `Review details`
- Ref: `ERR:TX_SUBMIT_FAILED`

## 4.2 Non-blocking context (inline warning)

When to use:
- S2 where task may continue with degraded confidence.

Copy requirements:
1. State degraded condition clearly
2. Offer refresh/retry path
3. Avoid alarming language if no immediate safety risk

Template:
- Inline warning + optional “Refresh” action

## 4.3 Retry context (toasts/transient feedback)

When to use:
- Retryable events where immediate reattempt is common.

Copy requirements:
1. Brief and action-oriented
2. Include remaining retries only if deterministic
3. Avoid technical stack traces

Template:
- "Request failed. Retry now or continue in read-only mode."

---

## 5) Technical-to-user mapping contract

Every thrown/returned error object must include:

- `code` (canonical code)
- `severity` (S0..S3)
- `retryable` (bool)
- `userActionKey` (localization key)
- `messageKey` (localization key)
- `context` (route/module/operation)
- `correlationId` (trace/support)

Mapping layers:
1. Technical source error (RPC/HTTP/contract/wallet)
2. Domain adapter maps to canonical code
3. UI copy resolver maps canonical code -> localized strings + actions

Non-negotiable rule:
- UI never renders raw backend/provider exception text to end users.

---

## 6) Localization-ready structure

All user-facing copy must be key-based and parameterized.

Recommended schema:

```json
{
  "errors": {
    "TX_SUBMIT_FAILED": {
      "title": "errors.tx_submit_failed.title",
      "body": "errors.tx_submit_failed.body",
      "actions": {
        "primary": "errors.actions.retry",
        "secondary": "errors.actions.review"
      }
    }
  }
}
```

Localization requirements:
1. No string concatenation at runtime for grammar-dependent phrases.
2. Use named interpolation variables (`{network}`, `{retryAfterSec}` etc.).
3. Reserve right-to-left safe layouts for error components.
4. Keep title <= 70 chars and body <= 180 chars baseline for mobile.

---

## 7) Context matrix (by product surface)

- **futarchy.ai**
  - Primary errors: `SYS_SERVICE_UNAVAILABLE`, `GOV_LINK_TARGET_INVALID`
  - Default presentation: non-blocking inline + fallback routing guidance

- **townhall.futarchy.ai**
  - Primary errors: `GOV_PROPOSAL_NOT_FOUND`, `GOV_PROPOSAL_STATE_CONFLICT`, `DATA_REGISTRY_UNAVAILABLE`
  - Presentation: blocking for missing/conflict states; non-blocking for stale data

- **fao.futarchy.ai**
  - Primary errors: `WALLET_WRONG_NETWORK`, `TX_QUOTE_UNAVAILABLE`, `TX_REVERTED_ONCHAIN`
  - Presentation: blocking near transaction CTAs; mandatory support reference for on-chain revert class

- **markets.futarchy.ai**
  - Primary errors: `DATA_CANDLES_STALE`, `TX_SLIPPAGE_EXCEEDED`, `TX_PENDING_TIMEOUT`
  - Presentation: split between degraded-market warning and transactional blocking modals

---

## 8) Operational linkage requirements

For S0/S1 errors, emit incident/telemetry linkage:
- `error_code`
- `surface`
- `flow_step`
- `correlation_id`
- `user_impact_class`

Dashboards should support:
1. top error codes by surface
2. retry success rate by code
3. unresolved blocking error rate trend

---

## 9) Acceptance check for T626

- Severity classes + canonical codes: **Yes** (sections 1–3)
- Copy standards by context (blocking/non-blocking/retry): **Yes** (section 4)
- Localization-ready structure: **Yes** (section 6)

---

## 10) Initial implementation notes (META-1 handoff)

1. Add `packages/error-taxonomy` in monorepo plan to house canonical code registry.
2. Add lint rule prohibiting raw exception text rendering in app components.
3. Add integration tests asserting:
   - canonical code presence
   - localized copy keys resolved
   - action buttons match retryability contract.
