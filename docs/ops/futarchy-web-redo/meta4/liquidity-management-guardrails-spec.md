# WEBREDO-M4-15 — Liquidity Management Actions + Guardrails Spec

Task: T685  
Parent: T599 (META-4)  
Status: Draft for review  
Date: 2026-02-28  
Owner: coder

## 1) Objective

Define liquidity management actions and safety guardrails that prevent unsafe operator/user behavior while preserving deterministic execution and recovery workflows.

Scope:
- allowed liquidity actions and mandatory preconditions,
- risk disclosures and irreversible-action confirmations,
- rollback and escalation workflow for failures or policy breaches.

Non-goals:
- designing market-making strategy,
- changing protocol-level settlement mechanics,
- bypassing governance/risk controls.

---

## 2) Allowed actions + preconditions (required)

### 2.1 Allowed liquidity actions

Canonical action set:
- `ADD_LIQUIDITY`
- `REMOVE_LIQUIDITY_PARTIAL`
- `REMOVE_LIQUIDITY_FULL`
- `REBALANCE_RANGE`
- `PAUSE_NEW_LIQUIDITY`
- `RESUME_NEW_LIQUIDITY`
- `EMERGENCY_WITHDRAW` (guarded/admin policy only)

### 2.2 Global preconditions (all actions)

Before any action is executable:
- actor permission and role validation,
- market state compatibility (`active|paused|emergency` policy-aware),
- dependency health check pass (RPC/indexer/quote health thresholds),
- simulation and slippage/risk checks pass,
- no unresolved critical incident lock for affected market.

### 2.3 Action-specific preconditions

#### ADD_LIQUIDITY
- collateral balance sufficient,
- min/max contribution bounds respected,
- target price/range parameters valid,
- projected exposure within configured risk caps.

#### REMOVE_LIQUIDITY_PARTIAL / FULL
- position ownership verified,
- withdrawable liquidity available,
- post-withdraw state not violating minimum depth policy unless emergency override.

#### REBALANCE_RANGE
- existing position present,
- new range is policy-compliant,
- migration path simulation shows no critical mismatch.

#### PAUSE/RESUME_NEW_LIQUIDITY
- operator/admin permissions,
- rationale provided and audit reason required.

#### EMERGENCY_WITHDRAW
- emergency mode active OR explicit break-glass authorization,
- dual-approval policy satisfied (if configured),
- incident reference required.

### 2.4 Deterministic precheck output contract

Every action precheck returns:
- `actionType`
- `marketId`
- `precheckStatus` (`pass|blocked|warning`)
- `failedChecks[]`
- `riskScore`
- `requiredConfirmations[]`
- `expiresAt`
- `policyVersion`

### 2.5 Guardrail hard-stops

Action must be blocked (non-overridable by standard UI) when:
- permission check fails,
- simulation mismatch is critical,
- market in restricted incident lock,
- dependency health in critical state for write path.

---

## 3) Risk disclosures and irreversible action confirmations (required)

### 3.1 Disclosure model

Each action must surface deterministic risk disclosures:
- potential slippage/execution variance,
- price impact / depth reduction implications,
- lockup/cooldown constraints,
- potential irreversible outcomes.

Disclosures are keyed by `riskDisclosureCode` for consistency.

### 3.2 Irreversible or high-impact actions

Actions requiring elevated confirmation:
- `REMOVE_LIQUIDITY_FULL`
- `REBALANCE_RANGE` crossing policy thresholds,
- `EMERGENCY_WITHDRAW`
- any action reducing market depth below configured floor.

### 3.3 Confirmation UX requirements

For elevated actions require:
- explicit checkbox acknowledgement of risk statement,
- confirmation summary showing before/after liquidity and exposure,
- typed confirmation phrase for irreversible actions,
- confirmation timeout (must re-confirm after expiry).

### 3.4 Safe defaults and anti-footgun controls

- default selection favors safer partial operations over full irreversible operations,
- disable one-click execution for high-impact actions,
- prevent execution if stale precheck/quote/simulation.

### 3.5 Disclosure traceability

For each executed action log:
- displayed risk disclosure codes,
- confirmation artifacts collected,
- user/operator acknowledgment timestamp,
- policy version used.

---

## 4) Rollback/escalation workflow (required)

### 4.1 Rollback eligibility model

Classify action outcomes:
- `REVERSIBLE_IMMEDIATE`
- `REVERSIBLE_COMPENSATING`
- `NON_REVERSIBLE`

Rollback policy depends on class and execution state.

### 4.2 Rollback workflow

On failure or unsafe post-condition:
1. detect failure class (`submit_failed|partial_executed|post_check_failed|policy_breach`),
2. freeze dependent follow-up actions,
3. if reversible, create rollback plan (`rollbackActionType`, `constraints`, `deadline`),
4. require confirmation for rollback execution,
5. execute rollback and run post-rollback reconciliation.

### 4.3 Escalation triggers

Escalate immediately when:
- non-reversible action leads to policy breach,
- rollback plan cannot be generated,
- repeated rollback failures,
- market depth falls below critical threshold,
- emergency action attempted outside allowed context.

### 4.4 Escalation tiers

- Tier 1: automated alert + guarded mode on affected market.
- Tier 2: operator incident with required acknowledgment.
- Tier 3: governance/security escalation for break-glass or systemic failure.

### 4.5 Escalation payload contract

Payload must include:
- action metadata (`actionId`, `actionType`, `marketId`, actor),
- precheck and confirmation artifacts,
- failure classification,
- rollback attempt history,
- current market risk state and user impact.

### 4.6 User/operator guidance during incident

- show deterministic incident status banner,
- expose safe next actions only (`retry`, `rollback`, `contact operator`),
- block unsafe actions until incident resolved or explicitly cleared.

---

## 5) Error taxonomy

Canonical error codes:
- `LIQUIDITY_PRECHECK_FAILED`
- `LIQUIDITY_ACTION_BLOCKED_POLICY`
- `LIQUIDITY_CONFIRMATION_INCOMPLETE`
- `LIQUIDITY_EXECUTION_PARTIAL`
- `LIQUIDITY_ROLLBACK_UNAVAILABLE`
- `LIQUIDITY_ESCALATION_REQUIRED`

Each error includes:
- `errorCode`
- `actionId`
- `actionType`
- `marketId`
- `policyVersion`
- `recommendedNextStep`

---

## 6) Auditability and telemetry

Audit fields:
- actionId
- actionType
- actor
- precheck result and failed checks
- risk disclosures shown
- confirmation artifacts
- execution tx hash(es)
- rollback/escalation trail

Required events:
- `liquidity_action_prechecked`
- `liquidity_action_confirmed`
- `liquidity_action_submitted`
- `liquidity_action_failed`
- `liquidity_rollback_started`
- `liquidity_rollback_completed`
- `liquidity_escalation_triggered`

---

## 7) Validation scenarios

1. Add liquidity happy path:
   - prechecks pass, disclosures shown, action executes.
2. Full removal high-impact action:
   - elevated confirmation required and logged.
3. Rebalance with stale precheck:
   - hard block until fresh precheck.
4. Partial execution with compensating rollback:
   - rollback plan generated, executed, reconciled.
5. Emergency withdraw outside emergency mode:
   - blocked + escalation trigger.

---

## 8) Acceptance mapping

- **Allowed actions + preconditions** → Section 2 defines canonical actions, global/action-specific preconditions, and hard-stop guardrails.
- **Risk disclosures and irreversible action confirmations** → Section 3 defines disclosures, elevated confirmations, and anti-footgun requirements.
- **Rollback/escalation workflow** → Section 4 defines rollback eligibility/process, escalation triggers/tiers, and incident guidance.
