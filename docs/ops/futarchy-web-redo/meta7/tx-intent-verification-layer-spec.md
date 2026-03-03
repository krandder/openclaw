# WEBREDO-M7-03 — Front-end Transaction Intent Verification Layer Spec

Date: 2026-03-03  
Task: T715  
Parent: T602 (META-7)  
Status: Execution-ready

## Objective

Specify a front-end transaction intent verification layer that presents human-readable confirmation details, compares intent vs. signed payload deterministically, and blocks mismatched transactions according to severity policy.

---

## 1) Scope

In scope:
- canonical intent schema and comparison rules,
- mismatch severity classification with warn/block actions,
- audit logging requirements for intent lifecycle and decision events.

Out of scope:
- wallet internals and signing-provider implementation,
- chain-specific smart contract security reviews.

---

## 2) Intent schema and comparison rules (required)

### 2.1 Canonical intent schema

Each transaction intent object must include:
- `intentId` (UUID/ULID, stable per confirmation flow),
- `sessionId` and `userContext` reference,
- `chainId`, `targetContract`, `methodSelector`, `methodName`,
- decoded parameter list with typed values,
- value transfer fields (`nativeValue`, `tokenTransfers[]`),
- spender/recipient addresses,
- risk flags (`isUnlimitedApproval`, `isDelegateCall`, `isUnknownContract`),
- expiry window (`createdAt`, `expiresAt`),
- policy version used for verification.

Schema version must be explicit (`intentSchemaVersion`).

### 2.2 Human-readable projection requirements

Before confirmation UI is shown, render a deterministic human-readable summary including:
- action verb (approve/swap/stake/transfer/etc.),
- asset symbols + exact amounts,
- destination/beneficiary labels,
- max spend or slippage-relevant bounds,
- network and fee context.

Projection must derive strictly from decoded intent, not wallet display strings.

### 2.3 Comparison sources

Verification compares:
1. **Declared intent** (front-end canonical object),
2. **Prepared tx payload** (unsigned transaction data),
3. **Final sign request payload** (wallet-bound data when available).

All comparisons must be deterministic and field-normalized.

### 2.4 Comparison normalization rules

Normalize before comparison:
- checksum/lowercase canonical address representation policy,
- integer/base-unit normalization for quantities,
- deterministic ordering for arrays/maps,
- canonical calldata decoding format,
- explicit null vs omitted field handling.

No heuristic string matching for critical fields.

### 2.5 Critical vs non-critical fields

Critical fields (mismatch can block):
- chain id,
- target contract,
- method selector,
- recipient/spender addresses,
- amount/value ceilings,
- permit/delegatecall/security-sensitive flags.

Non-critical fields (can warn):
- cosmetic labels,
- optional metadata hints,
- presentation-only annotations.

### 2.6 Comparison outcomes

Verification outcome enum:
- `MATCH_EXACT`,
- `MATCH_WITH_WARNINGS`,
- `MISMATCH_BLOCKED`,
- `VERIFICATION_UNAVAILABLE` (fail-closed by policy for high-risk flows).

Outcome must include machine-readable mismatch reasons.

Fail-closed verification rule:
- for any write flow classified `medium` or higher risk, `VERIFICATION_UNAVAILABLE` MUST map to blocked signing (`MISMATCH_BLOCKED`) until payload can be re-verified.

---

## 3) Mismatch severity actions (warn/block) (required)

### 3.1 Severity levels

Standard severity taxonomy:
- `info` (non-risk metadata drift),
- `warn` (material but user-overridable mismatch),
- `block` (critical mismatch, signing prohibited).

### 3.2 Warn action policy

For `warn` mismatches:
- require explicit user acknowledgement,
- show highlighted field-level diff,
- require secondary confirmation step for high-value transactions,
- continue only if policy allows warnings for this flow type.

### 3.3 Block action policy

For `block` mismatches:
- prevent sign action entirely,
- disable confirm CTA,
- show exact blocking reason and remediation guidance,
- require payload regeneration/re-intent before retry.

No “ignore and sign anyway” for block-class mismatches.

### 3.4 Severity mapping examples

Block-class examples:
- chain id drift,
- contract address mismatch,
- method selector mismatch,
- amount exceeds intended max,
- spender escalates to unlimited approval unexpectedly.

Warn-class examples:
- token symbol metadata mismatch with same contract,
- optional memo/presentation field drift,
- estimated fee variance within configured band.

### 3.5 Failure-mode policy

If decoder/policy engine cannot verify critical fields:
- classify as `block` by default for sensitive transaction types,
- optionally allow `warn` only for explicitly allowlisted low-risk operations,
- emit incident-level diagnostic event.

---

## 4) Audit logging requirements (required)

### 4.1 Mandatory audit events

Emit structured events for:
- `tx_intent.created`,
- `tx_intent.projected`,
- `tx_intent.verified`,
- `tx_intent.mismatch_detected`,
- `tx_intent.user_acknowledged_warning`,
- `tx_intent.block_enforced`,
- `tx_intent.sign_submitted` / `tx_intent.sign_aborted`.

### 4.2 Required audit fields

Each event must include:
- `intentId`, `sessionId`, `userId` (or pseudonymous actor id),
- policy and schema versions,
- chain id + contract/method identifiers,
- mismatch classification + field diffs,
- decision outcome (`warn_continue`, `blocked`, `aborted`),
- timestamp and correlation/request id.

### 4.3 Privacy and retention controls

Audit logs must:
- avoid raw secret material,
- redact sensitive payload fragments where required,
- apply retention policy by risk/audit class,
- support tamper-evident or append-only storage where mandated.

### 4.4 Forensics and replay support

Audit records must support deterministic replay of decision path:
- original normalized intent snapshot,
- normalized tx payload snapshot,
- rule set version and matched rules,
- final severity/action chosen.

Replay artifacts must be queryable for incident investigations.

---

## 5) QA checklist

Must verify:
- intent schema fully captures fields required for deterministic comparison,
- normalization and comparison produce stable outcomes across runs,
- warn/block behavior aligns with severity mapping,
- audit events contain required fields and preserve replayability.

---

## 6) Acceptance mapping

This spec satisfies T715 acceptance by defining:

- **Intent schema and comparison rules**: canonical schema, projection constraints, normalization rules, critical/non-critical field model, and deterministic outcome enum.
- **Mismatch severity actions (warn/block)**: severity taxonomy, explicit warn and block policies, failure-mode defaults, and concrete mapping examples.
- **Audit logging requirements**: mandatory event set, required fields, privacy/retention controls, and forensic replay support.
