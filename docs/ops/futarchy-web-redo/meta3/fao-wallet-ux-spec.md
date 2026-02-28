# WEBREDO-M3-06 — FAO Wallet UX Spec (chain mismatch, allowance, signature, connection)

Task: T662  
Parent: T598 (META-3)  
Status: Draft for review  
Date: 2026-02-28  
Owner: coder

## 1) Scope and goals

Define deterministic wallet prerequisite UX for FAO flows that require:
- wallet connection,
- correct chain/network,
- sufficient ERC-20 allowance (when required), and
- user signature or transaction confirmation.

Goals:
- eliminate ambiguous wallet states,
- provide explicit remediation steps for chain mismatch,
- standardize allowance/signature copy and warnings,
- reduce failed submissions caused by prerequisite drift.

Non-goals:
- redesign of wallet provider SDK internals,
- custom wallet transport protocols,
- changing contract semantics.

---

## 2) Deterministic state machine for wallet prerequisites (required)

The wallet gate operates as a strict state machine. UI actions and CTA enablement are derived from current state only.

### 2.1 Canonical states

1. `WALLET_DISCONNECTED`
2. `WALLET_CONNECTING`
3. `WALLET_CONNECTED_UNVERIFIED`
4. `CHAIN_MISMATCH`
5. `ALLOWANCE_REQUIRED`
6. `ALLOWANCE_PENDING`
7. `SIGNATURE_REQUIRED`
8. `SIGNATURE_PENDING`
9. `PREREQUISITES_SATISFIED`
10. `RECOVERABLE_ERROR`
11. `HARD_BLOCKED`

### 2.2 Transition rules

- `WALLET_DISCONNECTED -> WALLET_CONNECTING`
  - Trigger: user clicks Connect.
- `WALLET_CONNECTING -> WALLET_CONNECTED_UNVERIFIED`
  - Trigger: provider returns account.
- `WALLET_CONNECTED_UNVERIFIED -> CHAIN_MISMATCH`
  - Condition: `chainId != expectedChainId`.
- `WALLET_CONNECTED_UNVERIFIED -> ALLOWANCE_REQUIRED`
  - Condition: chain ok, allowance needed and insufficient.
- `WALLET_CONNECTED_UNVERIFIED -> SIGNATURE_REQUIRED`
  - Condition: chain ok, no allowance needed, signature needed.
- `WALLET_CONNECTED_UNVERIFIED -> PREREQUISITES_SATISFIED`
  - Condition: chain ok + allowance ok + signature not required.
- `CHAIN_MISMATCH -> WALLET_CONNECTED_UNVERIFIED`
  - Trigger: successful chain switch + revalidation.
- `ALLOWANCE_REQUIRED -> ALLOWANCE_PENDING`
  - Trigger: user initiates approve tx.
- `ALLOWANCE_PENDING -> SIGNATURE_REQUIRED`
  - Condition: approval confirmed and signature required.
- `ALLOWANCE_PENDING -> PREREQUISITES_SATISFIED`
  - Condition: approval confirmed and signature not required.
- `SIGNATURE_REQUIRED -> SIGNATURE_PENDING`
  - Trigger: user signs message/typed data.
- `SIGNATURE_PENDING -> PREREQUISITES_SATISFIED`
  - Condition: signature valid + fresh.
- Any transient failure -> `RECOVERABLE_ERROR`
- Any policy/security hard fail -> `HARD_BLOCKED`

### 2.3 Determinism guarantees

- Single source of truth: normalized wallet prerequisite state object.
- No implicit parallel transitions.
- Revalidation required on:
  - account change,
  - chain change,
  - provider reconnect,
  - allowance tx update,
  - signature expiry.

### 2.4 CTA contract by state

- `WALLET_DISCONNECTED`: show Connect CTA only.
- `CHAIN_MISMATCH`: show Switch Network CTA only.
- `ALLOWANCE_REQUIRED`: show Approve CTA and exact token/spender.
- `SIGNATURE_REQUIRED`: show Sign CTA with purpose preview.
- `PREREQUISITES_SATISFIED`: show primary action CTA.
- `RECOVERABLE_ERROR`: show Retry/Recheck CTA and failure detail.
- `HARD_BLOCKED`: disable primary actions and show support/escalation link.

---

## 3) Chain mismatch remediation flow (required)

### 3.1 Detection

Chain mismatch is detected before all write actions and continuously while form is open.

Signal fields:
- `expectedChainId`
- `currentChainId`
- `isSwitchSupported`
- `switchErrorCode`

### 3.2 UX sequence

1. Banner: “Wrong network detected.”
2. Show current vs expected network labels and chain IDs.
3. Primary CTA: `Switch to <expectedNetwork>`.
4. Secondary CTA: `View manual instructions`.
5. On successful switch: immediate revalidation and state transition.

### 3.3 Unsupported switch handling

If programmatic switching unsupported:
- provide explicit manual steps,
- keep action disabled until chain verified,
- preserve user input and wizard context.

### 3.4 Failure paths

- User rejects chain switch:
  - remain in `CHAIN_MISMATCH`, no silent fallback.
- RPC/provider error during switch:
  - enter `RECOVERABLE_ERROR` with retry option.
- Account changed mid-switch:
  - force full revalidation and warning toast.

### 3.5 Safety and copy constraints

- Never imply action executed on wrong chain.
- Never auto-submit after switch without explicit user action.
- Always restate target network before enabling submit.

---

## 4) Allowance and signature messaging standards (required)

### 4.1 Allowance messaging standard

Allowance prompts must display:
- token symbol and decimals-normalized amount,
- spender address (checksummed + abbreviated),
- whether allowance is exact or unlimited,
- estimated gas + confirmation note,
- revocation guidance link.

Required copy patterns:
- “Approve <amount> <token> for contract <address> on <network>.”
- “This step does not execute the final action; it authorizes spending.”

### 4.2 Signature messaging standard

Signature prompts must display:
- purpose summary (what is being authorized),
- scope and expiry/nonce,
- domain (app + chain context),
- safety warning for mismatch.

Required copy patterns:
- “Review message domain, nonce, and expiry before signing.”
- “If any field is unexpected, reject and retry.”

### 4.3 Warning tiers

- Info: normal prerequisite explanation.
- Warning: high allowance or broad scope.
- Critical: unexpected domain/chain/account mismatch.

### 4.4 Rejection handling language

If user rejects allowance/signature:
- show neutral message: “No changes were applied.”
- return to prerequisite-required state without data loss.
- keep next-step instructions visible.

### 4.5 Consistency standards

- Same term set across all FAO screens: Connect, Switch, Approve, Sign, Confirm.
- Never use ambiguous verbs like “Continue” for wallet-critical steps.
- Ensure localized strings preserve risk semantics.

---

## 5) Edge cases and hardening

- Wallet disconnect during pending tx/signature:
  - transition to `WALLET_DISCONNECTED`, preserve draft context.
- Chain changes after quote but before submit:
  - invalidate stale quote and require refresh.
- Allowance race condition (changed externally):
  - re-fetch on each submit intent; do not trust cached allowance.
- Signature replay risk:
  - require nonce + short expiry + domain binding.
- Provider throttling/timeouts:
  - exponential backoff + explicit user-facing delay notice.

---

## 6) Observability requirements

Track lifecycle events:
- `wallet_connect_started|succeeded|failed`
- `wallet_chain_mismatch_detected`
- `wallet_chain_switch_started|succeeded|failed`
- `wallet_allowance_prompted|approved|rejected|failed`
- `wallet_signature_prompted|signed|rejected|failed`
- `wallet_prerequisites_satisfied`

Attach context:
- `chainId`, `accountHash`, `actionType`, `errorClass`, `providerType`.

SLO targets:
- prerequisite completion success rate,
- median time from connect to satisfied,
- mismatch recovery success rate,
- rejection distribution by step.

---

## 7) Accessibility and interaction constraints

- Keyboard navigable controls for all remediation actions.
- Screen reader labels include chain/action specifics.
- Focus moves to blocking panel on state change.
- Color not sole risk signal; iconography + text required.
- Touch target min 44x44 CSS px on mobile.

---

## 8) Launch-readiness checklist

- [ ] All wallet states implemented and testable.
- [ ] Chain mismatch flow verified across supported wallets.
- [ ] Allowance/signature copy reviewed by product + security.
- [ ] Revalidation hooks wired for account/chain/provider changes.
- [ ] Metrics dashboard has prerequisite funnel visibility.

---

## 9) Acceptance mapping

- **Deterministic state machine for wallet prerequisites** → Section 2 defines canonical states, transitions, and CTA contract.
- **Chain mismatch remediation flow** → Section 3 defines mismatch detection, switch/manual remediation, and failure handling.
- **Allowance and signature messaging standards** → Section 4 defines mandatory copy, warning tiers, and rejection language.
