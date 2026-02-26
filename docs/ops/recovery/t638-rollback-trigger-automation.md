# T638 — Rollback-trigger automation + integration tests

Date: 2026-02-26 UTC  
Task: T638  
Parent: T617 (Recovery)

## Objective

Automate the rollback trigger evaluator so that the system exits unstable manual overrides/recovery actions as soon as defined instability patterns arise, and add deterministic integration tests that cover retrigger/new-detector/double-open conditions, paused-state enforcement, and escalation paths documented in `docs/ops/recovery/recovery-matrix.md` and `docs/ops/recovery/operator-overrides.md`.

---

## 1) Rollback trigger evaluator contract

### 1.1 Signals

Rollback decisions are driven by three independent signals that can fire during or after an operator override/recovery action:

1. **retrigger** — the same detector (`detectorId`, `commandClass`) fires again before the cooldown expires (configured `retryCooldownSec`). Under this signal rollback executes after exactly one new action and emits `rollback.retrigger` with the evidence that the detector still sees the failure.
2. **new detector** — a different detector class (e.g., `lane-stall`, `gateway-health`) fires while an override is still within the `monitoringWindowSec`. The evaluator treats this as escalation and links the rollback to `rollback.cross-detector`. The new detector’s evidence is captured in the rollback event metadata so postmortem easily reconstructs the sequence.
3. **double open** — the breaker associated with the last action transitions to `OPEN` twice within `doubleOpenWindowSec` (default 20 minutes) after a forced action. This indicates the manual fix did not stabilize the breaker and triggers `rollback.double_open` immediately.

### 1.2 Deterministic execution

- Rollback executes exactly once per detected signal. The evaluator compares the pending rollback token (`commandClass + actionId`) against the last rollback timestamp. If the action has already rolled back, the evaluator logs `rollback.ignored` and prevents another rollback invocation for the same action.
- Rollback actions are the inverse of the previous manual action (e.g., `pause -> resume` toggles, `force recover restart` -> `pause automation + restore last config`). The exact rollback mapping is defined in `recovery-matrix` per detector row and is embedded in the `rollbackPlan` property of the action log.
- Rollback requests are rate-limited by a dedicated `rollbackCooldownSec` (default 600s) and respect the same `retryBudget` gates as other automatic actions. After a rollback, the override/resumed automation stays in `paused` or `safe mode` until a new operator override is explicitly issued (per `operator-overrides.md`), ensuring there is no hidden auto-retry.

### 1.3 Audit & telemetry

Each rollback writes the `rollbackTrigger` event with fields:
- `eventId`, `timestampUtc`, `actor` (`system`), `triggerSignal`, `previousActionId`, `detectorEvidence`, `rollbackActionId`, `auditRef`.
- The rollback log references the preceding override/rescue entry so the T617 audit sink can link all manual paths (see `t636` audit sink enforcement).
- Telemetry keys emitted: `rollback.triggered`, `rollback.escalation`, `rollback.confirmed`.

---

## 2) Idempotence and background guardrails

- The evaluator keeps an in-memory (redis-backed) map of `actionId -> rollbackState` with states `pending`, `executed`, `stale`. Rollbacks only run when the state is `pending`; after execution it transitions to `executed`. If the same signal fires while state is `executed`, the evaluator does not re-run actions but logs `rollback.duplicate` for traceability.
- `rollbackState` entries expire after the `monitoringWindowSec` plus `recoveryCooldown` so that legitimate manual re-tries later (with new action IDs) are allowed.
- A `hiddenRetryGuard` flag is toggled to `true` whenever rollback executes; this flag disables any automatic recovery runner (scripts/retry loops) for the affected command class until the guard resets (the guard resets only when the operator explicitly resumes automation or after a configured `guardResetWindowSec`). This ensures **no hidden auto-retry continues after rollback** and matches the requirement in the acceptance criteria.
- The guard state is surfaced in the `task_log` entry so operators see that retries are suppressed (`guardState: rollback-paused`).

---

## 3) Integration test plan

Tests live under `tests/integration/recovery/` and exercise the actual automation runner in a sandboxed environment.

### 3.1 Test: retrigger rollback

1. Fire detector `gateway-health` causing operator override `force-recover restart` (mocked). The override marks `rollbackMonitor` active.
2. While monitoring window open, fire `gateway-health` again before the cooldown expires.
3. Assert rollback event emitted with `triggerSignal: retrigger`, automation runner paused (flag `rollback-paused`), and no new auto-retry commands enqueued.
4. Validate `task_log` contains rollback entry referencing the manual override ID.

### 3.2 Test: new detector rollback

1. Trigger `lane-stall` detector override.
2. Before monitoring window closes, trigger `session-lock` detector (new detector id).
3. Confirm rollback triggered with `triggerSignal: new detector`, history includes both evidences, and both detectors remain in `blocked` state for a configured `BARRIER_WINDOW` while escalation path (incident flagged) runs.
4. Verify integration scenario registers the escalation state (e.g., automation runner refuses to restart until manual release).

### 3.3 Test: double open rollback

1. Execute `force-recover restart` for `task-executor` (breaker initially CLOSED). After action, artificially set breaker to OPEN and then CLOSE then OPEN again within `doubleOpenWindowSec`.
2. Expect rollback event with `triggerSignal: double_open` and `rollbackActionId` pointing to the `resume` command.
3. Confirm the rollback action sets automation state to `paused` and logs `guardState: rollback-paused`. Ensure no replays or retries run automatically after the rollback.

### 3.4 Test: paused state + escalation path

1. Simulate rollback that pauses automation and escalates to operations (incident creation) per matrix severity (use severity `SEV-2` for coverage).
2. Assert the pause propagates to `cron`/`scheduler` (they must not send recovery commands). Check the escalated incident id is returned in API and matches `incident.py` log entry.
3. Validate the integration asserts the escalation remains until a mock `operator override` with `resume` and valid `reason` (per `operator-overrides.md`) runs.

---

## 4) Acceptance mapping

- **Retrigger/new-detector/double-open conditions trigger rollback deterministically**: covered by section 1 signal definitions and tests 3.1–3.3.
- **Rollback is idempotent**: Section 2 describes `rollbackState`, guard expiry, and `hiddenRetryGuard` ensuring no duplicate executions.
- **No hidden auto-retry continues after rollback**: `hiddenRetryGuard` plus integration tests assert the automation runner halts (3.1, 3.4).
- **Integration tests verify paused state and escalation path**: Section 3.4 details both assertions tied to `recovery-matrix` severity policies.
