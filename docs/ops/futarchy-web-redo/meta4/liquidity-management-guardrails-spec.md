# WEBREDO-M4-15 — Liquidity Management Actions + Guardrails Spec

Date: 2026-03-03  
Task: T685  
Parent: T599 (META-4)  
Status: Execution-ready  
Owner: coder

## 0) Review remediation note (Round 1)

This revision makes acceptance evidence directly verifiable in-file by explicitly including:
- action allowlist + risk-tier/elevated-confirmation baseline matrix (Sections 4, 4.1),
- deterministic global/action-specific preconditions and enforcement semantics (Section 5),
- mandatory risk disclosures + irreversible/high-impact confirmation protocol including `warningSnapshotHash` binding (Sections 6, 7, 7.4),
- rollback and escalation workflow with severity/release controls and ownership model (Sections 8, 9, 9.3, 9.4).

## 1) Purpose

Define the operational guardrail contract for liquidity management so that liquidity-affecting actions are:
- explicitly allowlisted,
- executed only under deterministic safety preconditions,
- accompanied by clear risk disclosure,
- protected with elevated confirmation for irreversible or high-impact changes,
- recoverable via explicit rollback/escalation paths when outcomes diverge from intent.

This spec answers:
- Which liquidity management actions are allowed in product scope?
- What must be true before each action can be executed?
- What user/operator confirmations are required for irreversible risk?
- How do we rollback or escalate when execution fails, drifts, or becomes uncertain?

This spec defines operational policy and execution guardrails. It does not define AMM curve math internals, market governance policy itself, or UI styling details.

## 2) In scope and non-goals

In scope:
- action allowlist for liquidity operations
- per-action preconditions and block reason codes
- disclosure requirements before execution
- irreversible/high-impact confirmation protocol
- rollback decision tree and manual escalation triggers
- auditability and event requirements for all liquidity actions

Out of scope:
- economic policy decisions for target liquidity levels per market
- treasury strategy and external hedging policy
- protocol-level smart contract changes

## 3) Core principles

1. **Allowlist only**: no liquidity write action outside the explicit action catalog.
2. **Fail closed on uncertainty**: if state, simulation, ownership, or chain health is uncertain, block write.
3. **Least surprise risk disclosure**: users/operators must see the exact exposure and downside before submit.
4. **Elevated consent for irreversible risk**: high-impact or non-reversible changes require two-step confirmation.
5. **Rollback first, escalate fast**: prefer deterministic rollback when safe; escalate immediately when state is ambiguous or loss threshold is exceeded.
6. **Traceable lineage**: every action attempt and rollback/escalation must be linked in one auditable chain.

## 4) Liquidity action catalog (normative allowlist)

Only the following actions are allowed in WEBREDO-M4-15 scope:

1. `ADD_LIQUIDITY`
   - Add collateral to an existing approved liquidity strategy/range.
2. `REMOVE_LIQUIDITY_PARTIAL`
   - Remove a bounded fraction of existing position liquidity.
3. `REMOVE_LIQUIDITY_FULL`
   - Fully withdraw liquidity from a managed position.
4. `REBALANCE_LIQUIDITY_RANGE`
   - Remove + re-add liquidity into a new approved range/band under one logical plan.
5. `CLAIM_FEES`
   - Claim accrued fees/rewards without changing strategy parameters.
6. `PAUSE_AUTOMATION`
   - Halt scheduled/automated liquidity actions for a market or strategy.
7. `RESUME_AUTOMATION`
   - Resume automation only after passing stale-state and policy checks.

All other liquidity-changing operations are denied with `ACTION_NOT_ALLOWLISTED`.

## 4.1 Action risk tiering and confirmation baseline

| Action | Default risk tier | Elevated confirmation required by default | Notes |
|---|---|---|---|
| `ADD_LIQUIDITY` | Medium | No (unless flagged `HIGH_IMPACT`) | Can still trigger elevated flow if concentration or notional thresholds are near limits. |
| `REMOVE_LIQUIDITY_PARTIAL` | Medium-High | No (unless depth-warning threshold crossed) | Must verify post-remove depth floor and settlement lock status. |
| `REMOVE_LIQUIDITY_FULL` | High | Yes | Treated as potentially effectively irreversible in thin markets. |
| `REBALANCE_LIQUIDITY_RANGE` | High | Conditional | Elevated if expected downtime, depth loss, or unwind-loss bounds exceed warning thresholds. |
| `CLAIM_FEES` | Low | No | Pure extraction action; cannot mutate range or concentration policy. |
| `PAUSE_AUTOMATION` | Low | No | Operationally reversible and safety-improving by default. |
| `RESUME_AUTOMATION` | Medium-High | Conditional | Elevated when resuming after incident or while near warning limits. |

## 5) Preconditions and gating (normative)

All actions MUST pass global preconditions plus action-specific checks.

## 5.1 Global preconditions (required for every write action)

- actor authorization verified (`RBAC_ALLOWED` or wallet role proof)
- market status allows liquidity updates (`marketLifecycle in {ACTIVE, PAUSED_WITH_LIQUIDITY_OPS_ALLOWED}`)
- wallet/account/chain context stable and supported
- deterministic quote + simulation bound to current intent hash
- chain/indexer health within policy thresholds (freshness, latency, reorg risk)
- no unresolved conflicting in-flight liquidity action for same scope key
- policy version and limits snapshot current (not stale)

Global block reason codes:
- `ACTOR_NOT_AUTHORIZED`
- `MARKET_STATE_BLOCKS_LIQUIDITY_ACTION`
- `WALLET_OR_CHAIN_CONTEXT_INVALID`
- `SIMULATION_REQUIRED_OR_STALE`
- `QUOTE_BINDING_INVALID`
- `DATA_FRESHNESS_UNSAFE`
- `CONFLICTING_ACTION_IN_FLIGHT`
- `POLICY_SNAPSHOT_STALE`

## 5.2 Action-specific preconditions

### A) `ADD_LIQUIDITY`

Required:
- source collateral balance >= required max-in buffer
- approvals/allowances sufficient per M4-09
- post-add concentration, inventory split, and utilization remain within policy limits
- projected slippage/price impact <= configured cap

Block reasons:
- `INSUFFICIENT_COLLATERAL_BALANCE`
- `APPROVAL_INSUFFICIENT_OR_PENDING`
- `POST_ADD_LIMIT_BREACH`
- `PRICE_IMPACT_OVER_LIMIT`

### B) `REMOVE_LIQUIDITY_PARTIAL`

Required:
- position exists and share-to-remove within `[minStep, maxStep]`
- projected post-remove liquidity depth >= minimum market safety floor
- no active settlement window lock preventing withdrawal

Block reasons:
- `POSITION_NOT_FOUND`
- `REMOVE_FRACTION_OUT_OF_BOUNDS`
- `POST_REMOVE_DEPTH_BELOW_FLOOR`
- `WITHDRAWAL_LOCK_ACTIVE`

### C) `REMOVE_LIQUIDITY_FULL`

Required:
- explicit acknowledgment that market depth may materially degrade
- fallback liquidity plan present OR market flagged for managed shutdown
- policy allows full exit for this strategy class

Block reasons:
- `FULL_EXIT_ACK_REQUIRED`
- `FALLBACK_PLAN_MISSING`
- `FULL_EXIT_POLICY_BLOCKED`

### D) `REBALANCE_LIQUIDITY_RANGE`

Required:
- rebalance plan includes deterministic remove leg and add leg simulation IDs
- projected downtime between remove and add <= policy max
- both legs pass independent limits and combined net exposure check

Block reasons:
- `REBALANCE_PLAN_INCOMPLETE`
- `REBALANCE_DOWNTIME_OVER_LIMIT`
- `REBALANCE_LEG_LIMIT_BREACH`
- `REBALANCE_NET_EXPOSURE_UNSAFE`

### E) `CLAIM_FEES`

Required:
- claim target exists and is claimable
- claim gas-cost ratio passes minimum efficiency threshold

Block reasons:
- `CLAIM_NOT_AVAILABLE`
- `CLAIM_EFFICIENCY_BELOW_THRESHOLD`

### F) `PAUSE_AUTOMATION` / `RESUME_AUTOMATION`

`PAUSE_AUTOMATION` required:
- scope key resolves unambiguously

`RESUME_AUTOMATION` required:
- no unresolved critical alerts
- latest health check + simulation pass for the strategy
- operator confirms resume rationale

Block reasons:
- `AUTOMATION_SCOPE_UNRESOLVED`
- `AUTOMATION_CRITICAL_ALERT_OPEN`
- `AUTOMATION_HEALTHCHECK_REQUIRED`
- `AUTOMATION_RESUME_CONFIRMATION_REQUIRED`

## 5.3 Precondition enforcement semantics (normative)

- Preconditions are evaluated in this order: **global gates -> action-specific gates -> disclosure freshness -> elevated confirmation gates**.
- Evaluation is fail-fast with a deterministic first block reason code.
- Every blocked action MUST still emit `liquidity_preconditions_result` with:
  - `reasonCode`
  - `scopeKey`
  - `policyVersion`
  - `inputHash`
  - `observedAt`
- Clients must treat all block reasons as authoritative and non-overridable in UI; bypass controls are forbidden.
- Retrying a blocked action is allowed only when one of the relevant inputs changed (policy version, balances, approvals, market state, or refreshed quote/simulation).

## 6) Risk disclosure contract

Before any write action submit, system MUST show a deterministic risk panel derived from current simulation/quote.

Minimum disclosure fields:
- action type and exact amount/percentage
- estimated token deltas (`maxIn`, `minOut`, expected position units)
- projected slippage / price impact
- expected fee impact (gas + protocol + spread)
- post-action liquidity depth and concentration deltas
- known downside scenarios (adverse move, partial fill, queue delay)
- whether operation is reversible, conditionally reversible, or effectively irreversible
- linked policy limits and which are near threshold

Disclosure rules:
- values must be timestamped and tied to `inputHash`
- if data becomes stale before signature, action resets to pre-submit gate
- if risk class increases between preview and sign, require re-disclosure and reconfirmation

Disclosure reason codes:
- `RISK_DISCLOSURE_MISSING`
- `RISK_DISCLOSURE_STALE`
- `RISK_CLASS_UPGRADED_RECONFIRM_REQUIRED`

## 7) Irreversible/high-impact confirmation protocol

## 7.1 Actions requiring elevated confirmation

Elevated confirmation is REQUIRED when any condition is true:
- action is `REMOVE_LIQUIDITY_FULL`
- rebalance or remove would drop depth below warning threshold
- projected loss from immediate unwind exceeds configured notional threshold
- action changes automation state from guarded to active (`RESUME_AUTOMATION` after incident)
- action flagged by policy engine as `HIGH_IMPACT`

## 7.2 Confirmation mechanics (normative)

For elevated actions, require all:
1. **Step 1: Explicit warning acknowledgement**
   - User/operator must acknowledge irreversible/high-impact warning.
2. **Step 2: Intent re-affirmation**
   - Re-enter deterministic confirmation phrase (or equivalent typed check) bound to `flowId`.
3. **Step 3: Cooldown hold**
   - Minimum hold window (e.g., 5-15 seconds policy-driven) before submit enabled.
4. **Step 4: Final submit confirmation**
   - One final explicit consent tied to the latest non-stale disclosure snapshot.

If any bound data changes during steps 1-4, invalidate confirmation and restart at step 1.

Confirmation block reasons:
- `ELEVATED_CONFIRMATION_REQUIRED`
- `CONFIRMATION_PHRASE_MISMATCH`
- `CONFIRMATION_COOLDOWN_ACTIVE`
- `CONFIRMATION_INVALIDATED_BY_STATE_CHANGE`

## 7.3 Irreversibility classification and required warning language

Each elevated confirmation MUST include one of the following irreversibility classes, computed from the latest simulation + market depth snapshot:

- `REVERSIBLE`
  - A compensating action is available now and is projected to keep the scope within policy limits.
- `CONDITIONALLY_REVERSIBLE`
  - A compensating action may be possible, but depends on market state, depth, or governance/operator approval at execution time.
- `EFFECTIVELY_IRREVERSIBLE`
  - No safe compensating action is currently available within policy limits, or unwind requires uncertain/manual intervention.

Warning copy requirements (minimum semantics, wording can vary):
- state the irreversibility class explicitly,
- state the worst-case near-term impact (depth loss, exposure increase, or unwind loss bound),
- state whether immediate rollback is expected to be available,
- state that proceeding may require incident escalation if post-state leaves policy bounds.

For `EFFECTIVELY_IRREVERSIBLE`, submit MUST be disabled until user/operator re-acknowledges the latest warning snapshot in the same confirmation session.

## 7.4 Mandatory warning payload for irreversible/high-impact submits

Every elevated warning panel MUST include this payload (human-readable plus machine-validated fields):

- `irreversibilityClass`
- `worstCaseDepthDeltaBps`
- `worstCaseUnwindLossNotional`
- `rollbackExpectedNow` (`true|false`)
- `policyLimitAtRisk[]`
- `incidentEscalationPossible` (`true|false`)
- `warningSnapshotHash`

The final submit button must bind to `warningSnapshotHash`; if hash mismatch occurs at submit-time, system MUST block with `CONFIRMATION_INVALIDATED_BY_STATE_CHANGE`.

## 8) Rollback workflow (normative)

Rollback is action-aware and only executed when safe + deterministic.

## 8.1 Rollback classes

1. `AUTO_ROLLBACK_SAFE`
   - Deterministic compensating action available and policy-approved.
2. `MANUAL_ROLLBACK_GUIDED`
   - System provides exact operator playbook, but requires human execution/approval.
3. `NO_SAFE_ROLLBACK`
   - Compensating action would increase risk; freeze further writes and escalate.

## 8.2 Rollback trigger conditions

Trigger rollback evaluation when:
- final reconciliation reports material under-delivery/over-exposure
- post-action limits breach caused by drift, reorg, or partial execution
- rebalance remove leg succeeded but add leg failed beyond retry budget
- automation resumed into immediate policy violation

Rollback reason codes:
- `ROLLBACK_TRIGGER_RECONCILIATION_MISMATCH`
- `ROLLBACK_TRIGGER_POLICY_BREACH`
- `ROLLBACK_TRIGGER_REBALANCE_HALF_APPLIED`
- `ROLLBACK_TRIGGER_AUTOMATION_UNSAFE_AFTER_RESUME`

## 8.3 Rollback decision tree

1. classify current state certainty (`CERTAIN` vs `UNCERTAIN`)
2. if `UNCERTAIN` -> skip auto rollback, escalate manual review
3. if `CERTAIN`, compute compensating action simulation
4. if compensation passes all preconditions + limits -> execute `AUTO_ROLLBACK_SAFE`
5. else if human-supervised rollback is possible -> enter `MANUAL_ROLLBACK_GUIDED`
6. else -> `NO_SAFE_ROLLBACK` and lock strategy/market writes

All rollback attempts must use a new `rollbackFlowId` linked to original `flowId`.

## 9) Escalation workflow (normative)

## 9.1 Escalation triggers

Escalate immediately on any of:
- uncertain chain/indexer state beyond retry budget
- unexplained inventory delta or accounting mismatch
- repeated guardrail failures for same scope above threshold
- rollback unavailable while policy breach remains active
- high-impact action executed with post-state outside hard limits

Escalation reason codes:
- `ESCALATE_STATE_UNCERTAIN`
- `ESCALATE_ACCOUNTING_MISMATCH`
- `ESCALATE_REPEATED_GUARDRAIL_FAILURE`
- `ESCALATE_ROLLBACK_UNAVAILABLE`
- `ESCALATE_HARD_LIMIT_BREACH`

## 9.2 Escalation actions

On escalation, system MUST:
- freeze new liquidity writes for affected scope (soft or hard lock per severity)
- create incident record with linked IDs and snapshots
- notify on-call/reviewer channel with deterministic summary
- provide operator next steps: observe, unwind candidate, governance/ops decision point
- require explicit human release before `RESUME_AUTOMATION` or new high-impact writes

## 9.3 Escalation severity + release workflow

Severity mapping (minimum):
- `SEV-1` (critical): hard-limit breach, accounting mismatch with uncertain state, or no-safe-rollback while exposure remains above hard limits
- `SEV-2` (high): repeated guardrail failures or rollback unavailable with exposure still above warning limits
- `SEV-3` (moderate): transient uncertainty that cleared after operator confirmation and no active limit breach

Required workflow:
1. **Contain** (immediate)
   - apply write lock (`hard` for SEV-1, `soft` for SEV-2/3)
   - cancel queued automation jobs for affected `scopeKey`
2. **Triage** (target: <= 15 minutes from trigger)
   - assign incident owner
   - confirm state certainty and current exposure against hard/warn limits
   - decide path: observe, guided rollback, governance decision
3. **Execute** (target: <= 60 minutes for SEV-1/2)
   - run approved remediation plan (rollback/unwind/manual controls)
   - record execution evidence and post-action reconciliation results
4. **Release** (human-gated)
   - two-person approval (`operator` + `reviewer`) required for SEV-1
   - single reviewer approval allowed for SEV-2/3 after reconciliation is `MATCH|ACCEPTED_WITHIN_POLICY`
   - resume automation only with a fresh simulation + risk disclosure snapshot

Release block reasons:
- `RELEASE_APPROVAL_MISSING`
- `RELEASE_RECONCILIATION_NOT_CLEAN`
- `RELEASE_SIMULATION_STALE`

## 9.4 Escalation ownership model (minimum)

- **Operator on duty (Responsible):** executes contain/triage/approved remediation steps.
- **Reviewer (Accountable):** approves release and validates reconciliation sufficiency.
- **Protocol/market specialist (Consulted):** required for `SEV-1` path selection and any manual unwind that changes strategy policy posture.
- **Stakeholders/on-call channel (Informed):** receive deterministic status updates at containment, remediation start, and release.

If Responsible/Accountable roles are missing at trigger-time, system MUST hold lock and block release with `RELEASE_APPROVAL_MISSING`.

## 10) Auditability and observability

## 10.1 Required identifiers

- `flowId`
- `intentId`
- `liquidityActionId`
- `scopeKey` (market + strategy + account context)
- `quoteId`, `simulationId`
- `policyVersion`, `limitsSnapshotId`
- `riskDisclosureId`
- `confirmationSessionId` (if elevated)
- `rollbackFlowId` (if triggered)
- `incidentId` (if escalated)

## 10.2 Required events

- `liquidity_action_requested`
- `liquidity_preconditions_result`
- `liquidity_risk_disclosed`
- `liquidity_elevated_confirmation_started`
- `liquidity_elevated_confirmation_completed`
- `liquidity_action_submitted`
- `liquidity_action_finalized`
- `liquidity_rollback_evaluated`
- `liquidity_rollback_executed`
- `liquidity_escalated`
- `liquidity_scope_frozen`
- `liquidity_scope_released`

Each event MUST include `reasonCode`, `severity`, `attemptIndex`, and linked IDs.

## 11) Deterministic policy reducer sketch

```text
run_liquidity_action(intent):
  assert action in ALLOWLIST else block(ACTION_NOT_ALLOWLISTED)

  pre = evaluate_global_and_action_preconditions(intent)
  if pre.blocked:
    return terminal(failed_recoverable_or_terminal(pre.reason))

  risk = build_risk_disclosure(intent)
  if risk.stale_or_missing:
    return block(RISK_DISCLOSURE_MISSING_OR_STALE)

  if requires_elevated_confirmation(intent, risk):
    conf = run_elevated_confirmation(intent, risk)
    if !conf.complete:
      return block(conf.reason)

  exec = execute_non_custodial_flow(intent)
  result = reconcile(exec)

  if result.needs_rollback:
    rb = evaluate_rollback(result)
    if rb.auto_safe:
      return execute_auto_rollback(rb)
    if rb.manual_possible:
      return escalate_with_manual_rollback(result)
    return escalate_no_safe_rollback(result)

  return terminal(result.verdict)
```

## 12) Acceptance mapping for WEBREDO-M4-15

- **allowed actions + preconditions**  
  Covered in sections 4 and 5 with explicit allowlist and global/action-specific gating criteria + reason codes.

- **risk disclosures and irreversible action confirmations**  
  Covered in sections 6 and 7 with required disclosure payload, staleness rules, and elevated multi-step confirmation protocol.

- **rollback/escalation workflow**  
  Covered in sections 8 and 9 with rollback classes, trigger conditions, decision tree, escalation triggers, and mandatory escalation actions.

## 13) Out of scope

- dynamic strategy optimization heuristics
- treasury capital allocation across markets
- legal/compliance messaging copy beyond operational risk disclosure contract