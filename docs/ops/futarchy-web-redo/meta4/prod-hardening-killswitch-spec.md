# T690 — Production Hardening + Kill-Switch Controls Spec

Date: 2026-02-27 UTC  
Parent: T599 (META-4)
Surface: `markets.futarchy.ai`

## Objective

Define production hardening controls and kill-switch strategy that minimizes blast radius during rollout, enables deterministic incident response, and enforces explicit launch go/no-go gates.

---

## 1) Scope and principles

In scope:
- runtime feature controls for market-critical capabilities
- incident response hooks that automatically and manually reduce risk
- rollback triggers and launch pass/fail rules for canary and full rollout

Principles:
1. **Safety over availability** when user funds, order integrity, or chain consistency is uncertain.
2. **Smallest effective kill-switch** first (component/action-level before global stop).
3. **Deterministic behavior** under incident conditions (no ambiguous partial states).
4. **Auditability** for every switch toggle, auto-trigger, and override.

---

## 2) Feature kill-switch taxonomy

## 2.1 Switch classes

1. **Presentation switches (UI-only)**
- hide/disable specific UI modules while backend remains available
- examples: chart module, advanced order helpers, non-critical panels

2. **Interaction switches (action-level)**
- disable specific user actions while preserving read access
- examples: disable buy CTA, disable sell CTA, disable quote refresh, disable approvals flow

3. **Workflow switches (flow-level)**
- disable complete workflows end-to-end
- examples: disable order placement flow, disable new position opens, disable withdrawals bridge path

4. **Domain switches (service/domain-level)**
- isolate subsystem by domain/service boundary
- examples: disable quote service dependency, disable simulation path, disable specific chain network trading

5. **Global safety switches (platform-level)**
- emergency read-only mode across markets
- hard maintenance-safe mode (all write/trade actions blocked)

## 2.2 Target granularity

Switch scope must support:
- global
- environment (`prod` only)
- chain/network (`chainId`)
- market segment/tag
- market ID (single-market quarantine)
- cohort (internal/canary users)

## 2.3 Default-safe semantics

- unknown switch state must default to safer behavior (deny write path).
- conflicting switches resolve to most restrictive outcome.
- client and server enforcement must both apply; server is source of truth.

---

## 3) Hardening controls baseline

Minimum controls required before full rollout:

1. **Config immutability + signed change path**
- switch manifests versioned in git-backed config
- emergency path allowed but requires incident ticket binding post-hoc

2. **Runtime guardrails**
- idempotency keys for order-submission API
- replay protection for critical write endpoints
- strict request schema validation

3. **Dependency circuit breakers**
- per-provider/service breakers for RPC, quote, simulation
- bounded retries with explicit timeout budgets

4. **Policy enforcement layers**
- UI guardrails to prevent invalid user intent
- backend policy enforcement to reject disallowed actions
- chain consistency checks before final write acceptance

5. **Operational hygiene**
- on-call ownership mapped per switch class
- runbooks linked in switch metadata
- dry-run verification in staging and canary cohort

---

## 4) Incident response hooks and rollback triggers

## 4.1 Incident response hooks (automatic)

Auto-hooks must evaluate continuously and execute predefined switch actions:

- **Hook A: elevated write failures**
  - trigger: write failure rate > 2% for 5 min
  - action: enable interaction switch for affected action path

- **Hook B: quote integrity breach**
  - trigger: quote-validation mismatch > 0.5% for 3 min
  - action: disable quote-dependent submit flow; keep read path

- **Hook C: chain/RPC inconsistency**
  - trigger: inconsistent head/finality checks in critical path
  - action: switch to maintenance-safe mode for affected chain

- **Hook D: latency collapse in critical journey**
  - trigger: trade-panel interactive p95 exceeds budget by >50% for 10 min
  - action: disable non-critical modules, then action-level gating if unresolved

## 4.2 Incident response hooks (manual)

Manual controls required:
- one-click runbook action for each switch class
- confirmation flow with reason code and incident ID
- optional time-boxed activation (`auto-expire`) where safe
- explicit “step-down” plan before re-enable

## 4.3 Rollback triggers

Immediate rollback or traffic reduction required when any condition is true:

1. Sev-1 tied to funds/order integrity
2. global `service-unavailable` state > 0.5% sessions for 5 min
3. order state divergence detected between backend and chain confirmation path
4. unresolved critical alert > 15 min during canary progression
5. repeated kill-switch oscillation (>3 toggles/30 min) indicating unstable state

Rollback actions:
- freeze canary progression
- reduce traffic to last known-good cohort level
- enable required restrictive switches
- announce user-facing status and ETA updates

---

## 5) Launch gate pass/fail criteria

## 5.1 Pre-launch pass criteria

All must pass:
- kill-switch classes available and tested (UI/action/workflow/domain/global)
- auto-hooks firing validated in simulation drills
- manual toggle permissions + audit logs validated
- rollback drill completed in staging with target recovery time <= 10 min
- no open Sev-1/Sev-2 tied to rollout stack

## 5.2 Canary progression pass criteria

Progression allowed only if all are true:
- no rollback trigger active
- critical error budgets within thresholds for last 30 min
- no unresolved high/critical incident
- switch activation rate not anomalous vs baseline

Fail conditions (halt progression):
- any rollback trigger active
- critical SLO breach sustained > 10 min
- inability to execute manual kill-switch within 2 min in drill/live

## 5.3 Full-launch pass criteria

Go to 100% only when:
- canary pass criteria met continuously for >= 60 min
- no critical switch left active without approved exception
- incident queue clear of unresolved rollout-critical alerts
- reviewer sign-off from product + SRE owners recorded

---

## 6) Audit and governance requirements

Every switch event must record:
- timestamp
- actor (`system` or user identity)
- switch class + scope
- prior state -> new state
- reason code
- linked incident/ticket ID
- expected expiry (if temporary)

Retention:
- immutable audit log retained >= 180 days
- dashboard view for last 24h switch activity

---

## 7) Validation checklist

1. verify each switch class can be toggled at supported scopes
2. verify most-restrictive-conflict resolution behavior
3. verify auto-hooks trigger expected switches in simulation
4. verify rollback trigger matrix executes correct response path
5. verify launch gate evaluator blocks progression on fail conditions
6. verify full audit fields captured for each switch event

---

## 8) Acceptance mapping (T690)

- **Feature kill-switch taxonomy**
  - Covered in section 2

- **Incident response hooks and rollback triggers**
  - Covered in section 4

- **Launch gate pass/fail criteria**
  - Covered in section 5
