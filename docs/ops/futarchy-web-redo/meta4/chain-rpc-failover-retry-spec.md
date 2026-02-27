# T681 — Chain/RPC Failover and Retry Strategy (Conservative)

Date: 2026-02-26 UTC  
Parent: T599 (META-4)

## Objective
Define a robust, conservative chain/RPC access policy for `markets.futarchy.ai` with:
- provider priority and fallback matrix
- bounded retry/backoff behavior
- clear user-visible degradation states and escalation rules

---

## 1) Design principles

1. **Correctness over freshness** — avoid serving potentially inconsistent chain state.
2. **Bounded retries** — never loop indefinitely; fail fast to controlled degraded modes.
3. **Deterministic provider routing** — explicit primary/fallback ordering, no random hopping.
4. **Blast-radius control** — per-provider circuit breakers and scoped degradation.
5. **Transparent UX** — users always see data/trade capability status when degraded.

---

## 2) Provider priority and fallback matrix

Provider roles:
- `P0_PRIMARY` — preferred RPC (lowest latency, highest reliability)
- `P1_SECONDARY` — warm standby
- `P2_TERTIARY` — cold fallback/emergency

Per chain/network, define:
- `chainId`
- `providers[]` with priority rank
- `methodsAllowed` per provider class
- `readOnlyAllowed` (bool)
- `writeAllowed` (bool)

## 2.1 Method routing policy

- Read methods (`eth_call`, `eth_getLogs`, `eth_blockNumber`):
  - start with P0
  - failover to P1 then P2 based on retry policy

- Write-path prep (`eth_estimateGas`, `eth_feeHistory`):
  - require provider in healthy write-capable state
  - fallback allowed P0 -> P1 only unless explicit emergency override

- Broadcast (`eth_sendRawTransaction`):
  - default to single selected healthy write provider
  - optional mirrored broadcast disabled by default (risk of nonce/conflict handling complexity)

## 2.2 Health thresholds for provider state

Provider states:
- `healthy`
- `degraded`
- `unhealthy`
- `tripped` (circuit open)

State transitions (default):
- unhealthy if timeout rate > 20% over 1 min or p95 latency > 3s
- tripped if consecutive hard failures >= 5 within 30s
- recover to degraded after 3 successful probes
- recover to healthy after 5 min stable below thresholds

---

## 4) Bounded retry and backoff policy

## 3.1 Retry classes

1. **Safe read retries** (idempotent)
2. **Write-prep retries** (bounded, stricter)
3. **Broadcast retries** (extremely conservative)

## 3.2 Default retry caps

- Read requests:
  - max attempts per provider: 2
  - max providers per request: 3 (P0->P1->P2)
  - absolute max attempts: 5

- Write-prep requests:
  - max attempts per provider: 1
  - max providers: 2 (P0->P1)
  - absolute max attempts: 2

- Broadcast requests:
  - no automatic blind retry on unknown outcome
  - retry only when explicit safe error class and tx hash not accepted
  - max automatic retries: 1

## 3.3 Backoff schedule

Exponential with jitter (full jitter):
- attempt 1->2: base 200ms (+/- random)
- attempt 2->3: base 500ms
- attempt 3->4: base 1000ms
- cap delay at 2s

Global request budget:
- total retry elapsed time budget <= 4s for UI reads
- <= 2s for quote/trade preflight

If budget exceeded: return degraded/error state without further retries.

## 3.4 Error classification

Retryable:
- network timeout
- 429 rate-limit (with capped backoff)
- transient 5xx upstream
- connection reset

Non-retryable:
- malformed request/validation error
- auth/credentials error
- chain mismatch/invalid network
- deterministic contract revert (for same payload)

---

## 4) Circuit breaker and failover control

Per-provider circuit breaker:
- open when tripped thresholds reached
- while open, normal traffic bypasses provider
- half-open probe every 30s with limited synthetic checks

Global chain degradation modes:
- `normal`: P0 primary healthy
- `degraded-read`: reads served with higher latency or fallback providers
- `degraded-write`: reads available, write actions partially/fully disabled
- `maintenance-safe`: all trade actions disabled, read-only with stale warning

Mode escalation logic:
- if P0 and P1 unhealthy => enter `degraded-read`
- if write-capable providers unavailable => enter `degraded-write`
- if no provider yields consistent head/finality checks => `maintenance-safe`

---

## 5) Consistency and safety checks

Before considering fallback response valid:
1. chainId must match expected network
2. block head drift against reference <= configured tolerance
3. finality/confirmation depth requirement satisfied for critical reads

If fallback provider returns conflicting chain head beyond tolerance:
- reject response for critical actions
- surface degraded state `RPC_INCONSISTENT_STATE`
- escalate to operator diagnostics

---

## 6) User-visible degradation states

Required UI status states:
- `rpc_ok` — normal
- `rpc_slow` — degraded latency, functional
- `rpc_readonly` — trading temporarily disabled, read-only data shown
- `rpc_unavailable` — chain data unavailable
- `rpc_inconsistent` — conflicting provider state, safety lock

UI behavior by state:

1. `rpc_ok`
- no banner, normal experience

2. `rpc_slow`
- non-blocking banner: "Network is slower than usual"
- trade allowed with warning

3. `rpc_readonly`
- blocking banner for trade CTAs
- disable buy/sell controls
- show estimated recovery and status link

4. `rpc_unavailable`
- high-visibility error banner
- data placeholders and retry button
- link to status page

5. `rpc_inconsistent`
- safety-critical banner
- disable write actions regardless of wallet state
- explain safety lock reason

All states must include:
- last successful chain update timestamp
- status page link
- correlation/reference id for support

---

## 7) Escalation policy

Escalation levels:
- `warning`: single-provider degradation, service still functional
- `high`: multi-provider degradation or prolonged slow state >10 min
- `critical`: write disabled globally, inconsistent chain state, or total outage

Actions:
1. warning
- notify on-call operator channel
- create diagnostics event

2. high
- page platform/data owners
- freeze canary progression if rollout active

3. critical
- enter maintenance-safe mode
- page incident commander
- send user-facing status update
- require explicit owner acknowledgment before restoring writes

---

## 8) Owner matrix

| Domain | Primary owner | Secondary owner | Responsibilities |
|---|---|---|---|
| Provider config and priority | Platform/SRE | Backend lead | maintain matrix, rotate providers, credential health |
| Retry/backoff policy | Backend lead | SRE | tune caps/delays, enforce budgets |
| UI degradation states | Frontend lead | Product owner | render state banners, disable/enable actions |
| Escalation and incident flow | SRE on-call | Incident commander | alerting, paging, incident lifecycle |

---

## 9) Observability requirements

Track per provider:
- request count
- success rate
- timeout rate
- p50/p95 latency
- breaker state transitions

Track global:
- current degradation mode
- write-disabled duration
- user-visible state distribution
- retry-attempt histogram
- failover count by method class

Alert thresholds:
- any provider tripped >3 times in 15 min => warning
- global degraded-write >5 min => high
- rpc_inconsistent triggered => critical immediate

---

### 10) Testing requirements

1. simulated timeout burst causes P0 trip and fallback to P1
2. retry budget exhaustion returns controlled degraded UI state
3. non-retryable errors do not retry
4. inconsistent chain head causes write lock (`rpc_inconsistent`)
5. recovery path from tripped -> half-open -> healthy validated

---

## 10) Acceptance mapping (T681)

- Provider priority/fallback matrix: **Yes** (section 2)
- Bounded retry/backoff policy: **Yes** (section 4)
- User-visible degradation states and escalation: **Yes** (sections 6 and 7)
