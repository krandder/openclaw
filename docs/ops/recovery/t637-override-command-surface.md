# T637 — Operator override command surface + authorization checks

Date: 2026-02-26 UTC  
Task: T637  
Parent: T617 (Recovery)

## Objective

Define the operator override surface (pause/resume/force-recover) with mandatory identity + reason capture, RBAC guardrails, audit integration, and deterministic behavior so operators can override automation safely and forcible recoveries execute exactly one action before returning to controlled state.

---

## 1) Command surface contract

### 1.1 Available commands

| Command | Input payload | Description |
|---|---|---|
| `pauseAutomation` | `{operatorId, operatorRole, reason, incidentId, expectedResumeWindow, ticketLink?}` | Pauses all automatic recovery actions; logs cooldown state and reason. Requires a valid incident reference. |
| `resumeAutomation` | `{operatorId, operatorRole, reason, ticketLink?, guardResetToken?}` | Releases pause only if safe-mode conditions satisfied or explicit override documented; reason mandatory. |
| `forceRecover` | `{operatorId, operatorRole, reason, targetDetectorId, actionClass, expectedRollbackPlan, validationEvidence[]}` | Executes exactly one recovery action (e.g., restart) bypassing breaker state; once the action completes, service returns to pause/safe mode until operator revalidates. | 

Commands are exposed over the recovery API (`POST /recovery/override`) and UI buttons (Townhall/Dashboard). Each command payload includes a deterministic `commandId` (UUID) and `correlationId` (journey). All commands must include `intent` (e.g., `pause-investigation`, `force-recover-gateway`, `resume-after-review`).

### 1.2 Identity + reason capture

- Operators must be pre-registered with roles (`hermes`, `orchestrator`, `approved-override`). Command execution filters by `operatorId` against the `operator.allowlist` (`docs/ops/recovery/operator-overrides.md`). Unauthorized hits return `403` and log audit entry `override.rejected` with `reason=unauthorized`.
- `reason` field must be non-empty and at least 20 characters explaining intent; validated on the server. Missing reason triggers `400` and audit log entry. Rich metadata (ticket link, detector evidence) is optional but encouraged.

### 1.3 Authorization guardrails

- Role checks:
  - `hermes`, `orchestrator`: full command suite.
  - `approved-override`: only `forceRecover` when assigned to a specific incident.
  - Others: no override commands allowed.
- Rate limits: `forceRecover` limited to 1 per hour per command class; disallowed if guard state `hiddenRetryGuard=active` (per T638)
- Incident linking: each override must reference an existing incident (via `incidentId` or `ticketLink`), otherwise rejection.
- Dry-run check: `forceRecover` triggers a `preflight` evaluation verifying detector evidence matches current state; failure (mismatch) blocks command and marks `override.rejected`.

### 1.4 Response contract

- Successful response returns `{commandId, status:completed|pending, auditRef, nextAllowedOverrideAt, hiddenRetryGuardState}`.
- UI uses `nextAllowedOverrideAt` to disable buttons and show countdown. `hiddenRetryGuardState` indicates whether background automation is suppressed until manual resume (per T638). 

---

## 2) Audit & telemetry

- All commands write audit entries (`override.recorded`, `override.result`) with fields:
  - `eventId`, `timestampUtc`, `operatorId`, `operatorRole`, `command`, `reason`, `targetDetector`, `source` (`ui/api`), `overrideOutcome` (`applied|blocked|rollback`), `ticketLink`.
  - Replies to T619 telemetry: `recovery.action.dispatched` for force recover, `recovery.suppression.update` for pause/resume.
- Missing audit entry causes command failure (fail-closed). `t636` audit sink ensures entries are persisted before executor enacts the command.
- Telemetry events emitted: `override.command.invoked`, `override.command.rejected`, `override.audit.viewed`, `override.forceRecover.singleActionExecuted` for confirmation of single action.

---

## 3) Force-recover execution contract

- The runner uses the recorded `actionClass` + `expectedRollbackPlan` to execute *exactly one* recovery action (restart, retry, rebind). The system prevents auto retries by setting `hiddenRetryGuard=active` and `pauseAutomation` after completion.
- If the action fails (error or detector re-fires), the system immediately triggers the rollback plan, emits `rollback.double_open` if applicable, and leaves automation paused. Operators must manually `resumeAutomation` with a new reason to re-enable auto actions.
- `forceRecover` response includes `performedActionId` so the audit log shows the single executed action and links to the `rollbackPlan` (per T638). The log ensures no additional actions occur until operator intervention.

---

## 4) Acceptance mapping

- **Pause/resume/force-recover commands with valid operator**: Section 1 defines command inputs, role filtering, rate limits, and response shape to ensure only authorized operators can execute them. 
- **Unauthorized/missing-reason rejections**: Section 1.2 outlines reason validation and `403/400` responses, Section 2 ensures audit entries for rejection events. 
- **Audit coverage**: Section 2 mandates audit entries before execution and ties telemetry to recovery logs (T619/T636). 
- **Force-recover single action + controlled state**: Section 3 describes the single-action execution contract, hidden retry guard interactions, rollback linkage, and requirement that automation stays paused until resume is explicitly invoked.

---

## 5) Next steps

1. Implement command handler in `scripts/recovery_guard.py` + `/recovery/override` API with RBAC validators.
2. Hook audit sink (T636) to require `override.recorded` entry before command proceeds.
3. Add UI buttons (Townhall Dashboard) with mandatory reason modal, disable state using `nextAllowedOverrideAt`, and explicit link to `docs/ops/recovery/operator-overrides.md` for operator guidance.
4. Verify with integration tests that only listed operators succeed, missing reasons reject, and force-recover runs exactly one action before automation stays paused (tie into T638 rollback scenarios).
