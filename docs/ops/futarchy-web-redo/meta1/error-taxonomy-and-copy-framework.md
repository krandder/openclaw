# T626 — Error Taxonomy + User-Facing Copy Framework

Date: 2026-02-27 UTC  
Parent: T596 (META-1)  
Source plan: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## Objective
Standardize cross-app error handling so technical failures consistently map to actionable, localization-ready user guidance across:
- `futarchy.ai`
- `markets.futarchy.ai`
- `townhall.futarchy.ai`
- `fao.futarchy.ai`

---

## 1) Severity classes (canonical)

Severity is classified by **user impact + action safety**, not implementation layer.

- **S0_CRITICAL_UNSAFE**
  - Meaning: unsafe/ambiguous state; continuing could cause harmful or irreversible outcomes.
  - UX: hard block + safe fallback/read-only + high-visibility warning.
  - Ops: immediate incident + pager.

- **S1_BLOCKING**
  - Meaning: core action cannot complete safely.
  - UX: blocking modal/page state with explicit recovery actions.
  - Ops: alert and SLO impact tracking.

- **S2_DEGRADED_RECOVERABLE**
  - Meaning: partial degradation; user may continue with caveats.
  - UX: inline warning/toast + retry/refresh path.
  - Ops: warning-level telemetry and trend monitoring.

- **S3_MINOR**
  - Meaning: cosmetic/minor friction; flow still succeeds.
  - UX: subtle inline hint/toast.
  - Ops: log/observe unless volume spike.

Escalation rule:
- if an S2 condition persists beyond configured threshold and blocks completion in practice, reclassify to S1 for that flow.

---

## 2) Canonical error code system

## Code format
`<DOMAIN>_<CONTEXT>_<CONDITION>` (upper snake case)

Examples:
- `WALLET_WRONG_NETWORK`
- `TX_SUBMIT_FAILED`
- `DATA_CANDLES_STALE`
- `GOV_PROPOSAL_STATE_CONFLICT`
- `SYS_SERVICE_UNAVAILABLE`

## Registry fields (required)
Each code must define:
- `code`
- `severity` (`S0`..`S3`)
- `retryable` (boolean)
- `userActionRequired` (boolean)
- `defaultPresentation` (`blocking` | `non_blocking` | `retry`)
- `messageKey` (i18n key)
- `actionKeys` (i18n keys)
- `supportRefRequired` (boolean)

Governance rules:
- codes are append-only and stable (no semantic reuse)
- deprecations require replacement code + migration note
- raw provider/backend strings must never be shown directly to end users

---

## 3) Baseline canonical code catalog

## Wallet/session domain
- `WALLET_NOT_CONNECTED` — S1, retryable=true
- `WALLET_WRONG_NETWORK` — S1, retryable=true
- `WALLET_PROVIDER_UNAVAILABLE` — S1, retryable=true
- `AUTH_SESSION_EXPIRED` — S1, retryable=true

## Transaction domain
- `TX_QUOTE_UNAVAILABLE` — S1, retryable=true
- `TX_SLIPPAGE_EXCEEDED` — S1, retryable=true
- `TX_SIGN_REJECTED` — S2, retryable=true
- `TX_SUBMIT_FAILED` — S1, retryable=true
- `TX_PENDING_TIMEOUT` — S2, retryable=true
- `TX_REVERTED_ONCHAIN` — S1, retryable=false (new tx may be needed after fix)
- `TX_APPROVAL_REDUNDANT` — S2, retryable=false

## Data domain
- `DATA_REGISTRY_UNAVAILABLE` — S1, retryable=true
- `DATA_CANDLES_UNAVAILABLE` — S1, retryable=true
- `DATA_CANDLES_STALE` — S2, retryable=true
- `DATA_STATE_INCONSISTENT` — S1, retryable=false (until reconciliation)
- `DATA_PARTIAL_RESULT` — S2, retryable=true

## Governance/domain-state domain
- `GOV_PROPOSAL_NOT_FOUND` — S1, retryable=false
- `GOV_PROPOSAL_STATE_CONFLICT` — S1, retryable=true
- `GOV_LINK_TARGET_INVALID` — S2, retryable=true

## Platform/ops domain
- `SYS_DEPENDENCY_DEGRADED` — S2, retryable=true
- `SYS_SERVICE_UNAVAILABLE` — S1, retryable=true
- `SYS_RATE_LIMITED` — S2, retryable=true
- `SYS_MAINTENANCE_MODE` — S2, retryable=false

---

## 4) Copy standards by context

## A) Blocking context (`blocking`)
Use for S0/S1 when user cannot safely continue.

Copy contract:
1. short title: what failed
2. one clear sentence: what it means now
3. one actionable next step
4. optional support reference for irreversible/opaque failure classes

Pattern:
- **Title:** imperative and user-centered
- **Body:** max 2 concise lines, plain language
- **Actions:** primary recovery + secondary safe exit/details

Example (`TX_SUBMIT_FAILED`):
- Title: `Can’t submit transaction`
- Body: `The network did not confirm submission. Your funds were not moved.`
- Actions: `Retry` / `Review details`
- Ref: `ERR:TX_SUBMIT_FAILED`

## B) Non-blocking context (`non_blocking`)
Use for S2 degradation where user can proceed.

Copy contract:
1. state degraded condition without panic language
2. provide refresh/retry path
3. clarify what may be stale/incomplete

Example (`DATA_CANDLES_STALE`):
- `Price chart is delayed. Refresh for latest candles.`

## C) Retry/transient context (`retry`)
Use for short-lived retryable failures.

Copy contract:
1. short and action-oriented
2. avoid technical internals
3. if deterministic, show retry wait (`{retryAfterSec}`)

Example:
- `Request failed. Retry now or continue in read-only mode.`

Tone rules (all contexts):
- no blame language
- no internal stack traces
- no unexplained jargon
- one message = one decision for user

---

## 5) Technical-to-user mapping contract

Every error object crossing UI boundary must include:
- `code`
- `severity`
- `retryable`
- `presentation`
- `messageKey`
- `actionKeys`
- `context` (surface/route/operation)
- `correlationId`

Mapping layers:
1. technical exception (RPC/HTTP/wallet/contract)
2. domain mapper resolves canonical code
3. copy resolver resolves localized user message/actions

Non-negotiable:
- UI must never render raw backend/provider text directly.

---

## 6) Localization-ready structure

All user-facing copy is key-based and parameterized.

Example registry entry:
```json
{
  "code": "TX_SUBMIT_FAILED",
  "severity": "S1_BLOCKING",
  "retryable": true,
  "defaultPresentation": "blocking",
  "messageKey": {
    "title": "errors.tx_submit_failed.title",
    "body": "errors.tx_submit_failed.body"
  },
  "actionKeys": {
    "primary": "errors.actions.retry",
    "secondary": "errors.actions.review_details"
  },
  "params": ["network", "correlationId"]
}
```

Localization requirements:
- no runtime string concatenation for grammar-sensitive content
- use named placeholders (`{network}`, `{retryAfterSec}`)
- enforce max length guidance for small screens
- support RTL-safe layout in error components

---

## 7) Surface-specific defaults

- `futarchy.ai`
  - common: `SYS_SERVICE_UNAVAILABLE`, `GOV_LINK_TARGET_INVALID`
  - default: non-blocking guidance with safe fallback links

- `markets.futarchy.ai`
  - common: `TX_SLIPPAGE_EXCEEDED`, `TX_PENDING_TIMEOUT`, `DATA_CANDLES_STALE`
  - default: blocking near submit; non-blocking for chart degradation

- `townhall.futarchy.ai`
  - common: `GOV_PROPOSAL_NOT_FOUND`, `GOV_PROPOSAL_STATE_CONFLICT`, `DATA_REGISTRY_UNAVAILABLE`
  - default: block on invalid lifecycle state, warn on staleness

- `fao.futarchy.ai`
  - common: `WALLET_WRONG_NETWORK`, `TX_QUOTE_UNAVAILABLE`, `TX_REVERTED_ONCHAIN`
  - default: blocking near tx call-to-action; include support ref for onchain reverts

---

## 8) Telemetry + incident linkage

For all S0/S1 emissions, log:
- `error_code`
- `severity`
- `surface`
- `flow_step`
- `correlation_id`
- `retryable`
- `presentation`

Minimum dashboards:
1. top blocking error codes by surface
2. retry-success rate by code
3. unresolved blocking-error trend
4. stale-data warning rate by surface

---

## 9) Acceptance mapping (T626)
- severity classes + canonical error codes: **satisfied** (Sections 1–3)
- copy standards by blocking/non-blocking/retry contexts: **satisfied** (Section 4)
- localization-ready structure: **satisfied** (Section 6)

---

## 10) Implementation handoff notes
1. implement canonical registry in `packages/error-taxonomy`.
2. add lint rule: disallow direct rendering of raw exception text.
3. add integration tests validating:
   - every surfaced error has canonical code
   - key-based copy resolves for enabled locales
   - button actions align with `retryable` + `presentation` contract.
