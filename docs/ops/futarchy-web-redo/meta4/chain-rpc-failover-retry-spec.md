# T681 — Chain/RPC Failover and Retry Strategy (Conservative)

Date: 2026-03-02 UTC  
Parent: T599 (META-4)

## 1) Objective

Define a conservative, deterministic chain/RPC resiliency policy for `markets.futarchy.ai` that guarantees:
- explicit provider priority and fallback behavior,
- strictly bounded retry/backoff,
- clear user-visible degradation and escalation states.

This spec applies to all EVM RPC access used by market reads, quote/preflight flows, and transaction broadcast.

---

## 2) Design principles

1. **Safety over liveness**: disable writes when chain state confidence is low.
2. **Bounded work**: each request has hard caps (attempts, time budget, providers).
3. **Deterministic routing**: fixed order (`P0 -> P1 -> P2`), no random hopping.
4. **Scoped blast radius**: provider-level circuit breakers; no global storm retries.
5. **Honest UX**: users always see current chain health capability.

---

## 3) Provider priority/fallback matrix

### 3.1 Provider tiers (per chain)

Each supported chain MUST configure exactly three logical tiers:
- `P0_PRIMARY` (hot, preferred low latency)
- `P1_SECONDARY` (hot standby)
- `P2_TERTIARY` (cold/emergency fallback)

Allowed provider state machine:
- `healthy`
- `degraded`
- `unhealthy`
- `tripped` (breaker open; no normal traffic)

### 3.2 Method-class routing matrix

| Method class | Examples | Primary route | Fallback route | Hard stop |
|---|---|---|---|---|
| Read (idempotent) | `eth_call`, `eth_getLogs`, `eth_blockNumber` | `P0` | `P1`, then `P2` | After retry budget/attempt cap |
| Write preflight | `eth_estimateGas`, `eth_feeHistory`, nonce checks | `P0` | `P1` only | Never use `P2` automatically |
| Broadcast | `eth_sendRawTransaction` | One selected healthy write provider (`P0` else `P1`) | No blind provider hopping | Stop on unknown outcome |

### 3.3 Chain-level provider eligibility

A provider is **write-eligible** only if all are true:
- provider state is `healthy` or `degraded` (not `unhealthy/tripped`),
- chainId matches expected chain,
- head lag is within threshold (<= 2 blocks from reference),
- finality check passes for chain policy.

If no write-eligible provider exists, global mode MUST move to `degraded_write`.

---

## 4) Bounded retry and backoff policy

### 4.1 Retry classes and conservative caps

1) **Read requests**
- provider attempts: max **2** per provider
- provider fanout: max **3** providers (`P0 -> P1 -> P2`)
- absolute attempts: max **5**
- per-attempt timeout: **1200 ms**
- total request budget: **4000 ms**

2) **Write preflight requests**
- provider attempts: max **1** per provider
- provider fanout: max **2** providers (`P0 -> P1`)
- absolute attempts: max **2**
- per-attempt timeout: **1000 ms**
- total request budget: **2000 ms**

3) **Broadcast requests**
- automatic retries: max **1**, only for explicit safe-transient errors
- **no auto-retry** when outcome is unknown (timeout after send / ambiguous response)
- mirrored multi-provider broadcast is **disabled by default**

### 4.2 Backoff schedule (full jitter)

Base delays per retry step:
- retry #1: `200 ms`
- retry #2: `500 ms`
- retry #3+: `1000 ms` (capped)

Apply full jitter in `[0, base]`.

### 4.3 Retryable vs non-retryable errors

Retryable:
- transport timeout,
- HTTP `429` (rate-limited),
- transient `5xx`,
- connection reset / upstream unavailable.

Non-retryable:
- invalid params / malformed request,
- auth/credentials errors,
- chain mismatch,
- deterministic contract revert for same payload.

---

## 5) Circuit breaker and failover controls

### 5.1 Provider breaker thresholds

A provider is marked `unhealthy` if either condition holds over a rolling 60s window:
- timeout/error rate > **20%**, or
- p95 latency > **3000 ms**.

A provider breaker is opened (`tripped`) when:
- hard failures >= **5** within **30s**.

Recovery policy:
- half-open probe every **30s**,
- move `tripped -> degraded` after **3** consecutive successful probes,
- move `degraded -> healthy` after **5 min** under thresholds.

### 5.2 Global mode transitions

- `normal`: `P0` healthy for read + write
- `degraded_read`: reads require fallback and/or exceed latency SLO
- `degraded_write`: reads available, writes disabled due to no write-eligible provider
- `maintenance_safe`: no provider can provide consistent chain state; force read-only safety lock

Escalate mode immediately when conditions match; do not wait for user action.

---

## 6) Consistency guardrails (safety lock)

Before accepting fallback data for critical views/actions:
1. expected `chainId` match,
2. head drift <= **2 blocks** versus reference,
3. finality depth requirement met (per chain config).

If checks fail, set UI/system state to `rpc_inconsistent`, disable writes, and trigger critical escalation.

---

## 7) User-visible degradation states

Required client states:
- `rpc_ok`
- `rpc_slow`
- `rpc_readonly`
- `rpc_unavailable`
- `rpc_inconsistent`

Behavior contract:

1) `rpc_ok`
- no warning banner
- all actions enabled

2) `rpc_slow`
- non-blocking warning
- trading stays enabled
- latency note displayed

3) `rpc_readonly`
- blocking warning for trade actions
- buy/sell/submit disabled
- read views remain available

4) `rpc_unavailable`
- high-visibility outage banner
- data placeholders + manual retry affordance

5) `rpc_inconsistent`
- safety-lock banner
- all write paths disabled regardless of wallet state
- clear reason: inconsistent chain state across providers

Every non-OK state MUST surface:
- last successful chain update timestamp,
- status page/degraded-details link,
- support correlation ID.

---

## 8) Escalation policy

Severity levels:

- **warning**
  - trigger: single-provider degradation while service still functional
  - action: notify on-call channel + record diagnostics event

- **high**
  - trigger: multi-provider degradation OR `degraded_read`/`rpc_slow` > 10 min OR `degraded_write` > 5 min
  - action: page platform/backend owners; pause active canary/rollout progression

- **critical**
  - trigger: `rpc_inconsistent`, global write disable, or total RPC unavailability
  - action: enter `maintenance_safe`, page incident commander, publish user-facing status update, require explicit owner acknowledgment before write re-enable

---

## 9) Observability requirements

Per provider (per chain):
- request volume,
- success/error/timeout rates,
- p50/p95 latency,
- breaker transitions (`healthy/degraded/unhealthy/tripped`).

Global:
- current degradation mode,
- user-visible state distribution,
- failover count by method class,
- retry attempt histogram,
- write-disabled duration.

Alert rules:
- provider tripped > 3 times in 15 min => warning,
- `degraded_write` > 5 min => high,
- any `rpc_inconsistent` event => critical immediate.

---

## 10) Acceptance mapping (T681)

- Provider priority/fallback matrix: **Section 3**
- Bounded retry/backoff policy: **Section 4**
- User-visible degradation states and escalation: **Sections 7–8**
