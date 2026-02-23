# FAOSale dashboard — verification + operator runbook (T377)

## Objective
Guarantee that dashboard values match on-chain state before operators use the panel for decisions.

## Verification checklist (must pass in order)

1. **Environment sanity**
   - Confirm active network/chain id in the dashboard matches intended environment.
   - Confirm contract addresses shown by the dashboard match the canonical deployment registry.
2. **Token/asset metadata**
   - Verify token symbols, decimals, and display precision are correct.
   - Verify base/quote orientation (no pair inversion).
3. **Core on-chain counters**
   - Compare dashboard total raised/sold/remaining with direct contract reads.
   - Compare participant count and finalized rounds with contract state.
4. **Price + timing windows**
   - Validate current phase, start/end timestamps, and countdown against chain timestamps.
   - Validate current price/tier against contract getter outputs.
5. **Recent activity parity**
   - Sample the latest transactions/events and confirm they appear in dashboard activity feed.
   - Confirm tx hash links resolve and values shown equal decoded event values.
6. **Failure-path checks**
   - Verify dashboard behavior for paused sale / ended sale / cap reached states.
   - Confirm warning banners and disabled actions reflect contract state.

## Operator execution flow

1. Open dashboard and capture snapshot timestamp (UTC).
2. Run contract reads (RPC/script) for the checklist fields above.
3. Fill verification table (below) with `dashboard`, `onchain`, `delta`, `result`.
4. If all rows pass, mark run as **VERIFIED** and keep evidence links.
5. If any row fails, mark **MISMATCH**, do not rely on dashboard for operations, and escalate.

## Verification table template

| Field | Dashboard value | On-chain value | Delta | Result |
|---|---:|---:|---:|---|
| totalRaised |  |  |  | pass/fail |
| totalSold |  |  |  | pass/fail |
| remainingAllocation |  |  |  | pass/fail |
| currentPhase |  |  |  | pass/fail |
| phaseEndsAt |  |  |  | pass/fail |
| participantCount |  |  |  | pass/fail |

## Escalation protocol

- Severity: **high** when numerical mismatch affects funding/sales decisions.
- Open/append TASK_LOG evidence with mismatch details: field, expected, actual, tx/block reference.
- Freeze operator actions depending on mismatched value until reconciled.
- Assign owner for root-cause and fix (indexer lag, decode bug, wrong contract map, rounding bug, etc.).

## Acceptance gate for this runbook

Runbook is considered usable when:
- Checklist is complete and ordered.
- Verification table template is present.
- Escalation path is explicit and actionable.
