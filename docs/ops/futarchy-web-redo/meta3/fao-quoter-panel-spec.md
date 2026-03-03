# WEBREDO-M3-03 — FAO Quoter Panel Spec (Buy / Sell / Ragequit)

Date: 2026-03-03  
Task: T659  
Parent: T598 (META-3)  
Status: Execution-ready

## Objective

Define deterministic quoter behavior and guardrails for FAO buy/sell/ragequit flows, including quote precision policy, slippage/min-received semantics, invalid-quote fallback handling, and anti-misleading UX standards.

---

## 1) Scope

Panel modes:
- `buy`
- `sell`
- `ragequit` (if feature-flag enabled)

Panel responsibilities:
- collect amount/side input,
- compute and display deterministic quote outputs,
- compute min-received/price-impact/slippage implications,
- block unsafe submission states,
- present accurate risk and freshness disclosures.

---

## 2) Deterministic quote model

## 2.1 Canonical quote payload

Every quote response must include:
- `quoteId` (deterministic hash/reference)
- `side` (`buy|sell|ragequit`)
- `amountInRaw` (base units)
- `amountOutRaw` (base units)
- `priceRaw` (ratio in fixed precision)
- `feeRaw`
- `priceImpactBps`
- `slippageBpsUsed`
- `minReceivedRaw` (for sell/ragequit) or `maxSpentRaw` (for buy if applicable)
- `expiresAt`
- `source` (`onchain_call|aggregator|fallback_model`)
- `asOf`
- `freshnessState` (`fresh|stale|degraded|unknown`)

No submit without a quote payload that satisfies this schema.

## 2.2 Precision rules (required)

- internal math uses integers/base units only (no float math in critical path).
- user display rounds for readability, but raw values drive execution.
- quote comparisons and min-received checks use raw values.
- if token decimals are unavailable/invalid, quoting enters `degraded` and submit is blocked.

Determinism constraints:
- identical `(chainId, side, amountInRaw, slippageBps, quoteConfigVersion, blockRef)` must produce identical quote output,
- if quote source cannot provide deterministic `blockRef`/snapshot marker, quote is non-executable (`degraded_readonly`).

Formatting policy:
- displayed token amounts may be rounded, but hover/expanded detail reveals full precision or sufficient decimal detail.
- always show both user-friendly and execution-critical values where ambiguity could exist.

---

## 3) Slippage + min-received semantics (required)

## 3.1 Slippage definition

`slippageBps` = user (or policy) tolerance on quote deterioration between quote issuance and execution.

Defaults:
- safe default configured per side and chain.
- tighter cap for ragequit if required by policy.
- hard maximum slippage ceiling enforced by runtime config.

## 3.2 Min-received semantics

For `sell` and `ragequit`:
- `minReceivedRaw = floor(amountOutRaw * (1 - slippageBps/10000))`
- `minReceivedRaw` must be explicitly displayed before confirm.
- tx calldata must encode this guard parameter where supported.

For `buy` (if exact-in mode):
- min output semantics are equivalent and must be encoded as guard.

For `buy` (if exact-out mode):
- `maxSpentRaw` guard must be shown and enforced.

## 3.3 Freshness interaction

- if quote expired or stale beyond threshold, min-received guard must be recomputed from refreshed quote before enabling submit.
- stale quote cannot be silently reused.

---

## 4) Invalid quote and fallback handling (required)

## 4.1 Invalid quote conditions

Treat as invalid when any condition holds:
- missing required quote fields,
- non-positive `amountOutRaw` for positive input,
- arithmetic inconsistency between price, amount, and fee fields beyond tolerance,
- expired `expiresAt`,
- unsupported source version or signature mismatch,
- token decimal/config mismatch.

Behavior:
- panel status -> `quote_invalid`
- disable submit
- show actionable retry guidance
- emit telemetry event

## 4.2 Fallback hierarchy

Preferred order:
1. primary deterministic quote source
2. secondary deterministic quote source
3. safe fallback model (read-only estimate; non-executable)

Rules:
- if fallback is estimate-only, panel must label “Estimate only — cannot execute” and disable submit.
- never submit using unverified fallback estimates.

## 4.3 Degraded mode

When only degraded quote sources are available:
- show degraded banner + source provenance
- maintain read-only estimates if possible
- enforce execution lock until executable-quality quote returns

---

## 5) Anti-misleading UX copy and warnings (required)

## 5.1 Copy standards

Must avoid implying certainty when outcome is probabilistic or latency-sensitive.

Required wording patterns:
- “Estimated output” (not “You will receive” unless on-chain guaranteed semantics apply)
- “Minimum received (execution guard)”
- “Values can change before confirmation due to market movement and latency.”

Prohibited patterns:
- guaranteed language without hard guarantees
- hidden fees/impact in collapsed sections by default
- ambiguous units (must include token symbols and decimals context)

## 5.2 Warning tiers

- `info`: minor drift possible, quote fresh
- `warning`: notable price impact, elevated slippage, or stale quote near threshold
- `critical`: invalid quote, severe impact, or degraded/untrusted source -> submit blocked

Trigger examples:
- price impact > configured warning threshold -> warning banner
- price impact > critical threshold -> critical banner + secondary confirmation
- slippage > recommended threshold -> warning with rationale

Default threshold baselines (configurable by chain/policy):
- `priceImpactBps > 100` => warning,
- `priceImpactBps > 300` => critical,
- `slippageBps > 200` => warning,
- `slippageBps > hardMaxSlippageBps` => submit blocked.

## 5.3 Confirmation content

Before submit, confirmation modal must include:
- side and input amount
- estimated output
- min received / max spent guard
- fee and price impact
- quote timestamp/freshness
- warning summary if any

---

## 6) Panel state machine

States:
- `idle`
- `input_invalid`
- `quoting`
- `quote_ready`
- `quote_stale`
- `quote_invalid`
- `degraded_readonly`
- `ready_to_confirm`
- `submitting`

Transitions:
- `quote_ready -> ready_to_confirm` only if all preflight checks pass.
- `quote_stale|quote_invalid|degraded_readonly` must force non-submittable state.
- `input change` invalidates prior quote unless change is purely display-formatting.

---

## 7) Risk safeguards by action type

Buy:
- warn on high price impact and large spend concentration.
- show max spend guard where applicable.

Sell:
- show estimated proceeds and min received.
- warn if sale materially increases exposure concentration elsewhere.

Ragequit:
- always show irreversible/impact warning if applicable.
- require explicit acknowledgement checkbox for high-impact exits.
- stricter freshness and slippage caps by default.

---

## 8) Failure/retry behavior

Retryable quote failures:
- transient RPC/indexer timeout,
- temporary source unavailable.

Non-retryable without input/config change:
- unsupported token pair,
- invalid decimals/config,
- feature disabled.

Retry UX:
- explicit `Retry quote` action,
- cooldown for rapid repeated failures,
- preserve user input across retries.

---

## 9) Telemetry and audit requirements

Events:
- `fao.quote.requested`
- `fao.quote.ready`
- `fao.quote.invalid`
- `fao.quote.degraded`
- `fao.quote.retry`
- `fao.quote.submit_blocked`

Required fields:
- side, chainId, token pair/context
- quote source + freshness state
- slippage bps, price impact bps
- block reason code if submit blocked
- correlation id for tx handoff

---

## 10) QA acceptance checklist

Must validate:
- precision invariants hold with base-unit math,
- min-received/max-spent guards match tx parameters,
- stale/expired/invalid quotes block submit,
- fallback estimate mode cannot execute,
- warning copy appears for configured thresholds,
- ragequit path enforces stricter safeguards and acknowledgement.

---

## 11) Acceptance mapping

This spec satisfies T659 acceptance by defining:

- **Quote precision, slippage, and min-received semantics**: base-unit deterministic math, explicit formulas, guard parameter requirements.
- **Invalid-quote/fallback handling**: strict invalid conditions, fallback hierarchy, degraded read-only mode, and submit lock rules.
- **Anti-misleading UX copy and warnings**: required/prohibited copy patterns, warning tiers, and mandatory confirmation disclosures.
