# T441 — Operational Runbook + Admin Procedures

## Scope
This runbook defines the operational lifecycle for Snapshot link registry administration, including:
- add/remove admins
- rotate owner
- set/update/remove links
- reconciliation checks
- incident recovery for bad mapping entries
- multi-admin governance and audits

## Roles
- **Owner**: final authority for critical changes (owner rotation, emergency revoke).
- **Admin**: can manage links and perform routine maintenance.
- **Auditor (read-only)**: verifies integrity and change history.

## Change-control principles
1. Every write action must be attributable (who, when, what changed).
2. Prefer two-step critical operations (propose + verify) for owner/admin mutations.
3. Emergency actions are allowed, but must be reconciled post-incident.
4. No silent deletions: removals must include reason and recovery path.

## Standard procedures

### 1) Add admin
1. Verify requester authorization (owner-approved ticket/reference).
2. Confirm target identity (address/account) and environment.
3. Execute grant-admin action.
4. Re-read admin list to confirm mutation persisted.
5. Record evidence (before/after admin set, tx/hash/ref, operator, UTC timestamp).

Success criteria:
- target appears in canonical admin list
- audit record exists with immutable reference

### 2) Remove admin
1. Confirm removal authorization and blast-radius check.
2. Ensure at least one active admin remains (or owner fallback confirmed).
3. Execute revoke-admin action.
4. Re-read admin list and verify target removed.
5. Log reason, initiator, and verification evidence.

Success criteria:
- removed admin absent from canonical list
- continuity preserved (no orphaned control)

### 3) Rotate owner
1. Validate governance approval for rotation.
2. Confirm new owner can authenticate/sign actions.
3. Execute owner transfer.
4. Verify owner readback equals expected identity.
5. Immediately run post-rotation smoke (admin list read + non-destructive check).

Success criteria:
- owner readback matches new owner
- control-plane remains operational after rotation

### 4) Set / update / remove links
1. Validate subject ID and canonical target URL/resource.
2. For updates, capture previous value snapshot.
3. Execute set/update/remove operation.
4. Re-read mapping and compare expected state.
5. Record mutation evidence and reason.

Success criteria:
- mapping state equals intended value
- stale/incorrect entry no longer active

## Reconciliation checks
Run on schedule and after any critical mutation.

Checklist:
- admin list matches expected governance source
- owner identity matches approved record
- link count and key IDs match expected inventory
- no duplicate/conflicting mappings
- no dangling entries pointing to invalid targets

Output format:
- UTC timestamp
- scope checked
- mismatches (if any)
- action taken / ticket created

## Incident recovery: bad mapping entry

### Trigger
Detected incorrect, stale, malicious, or conflicting mapping.

### Containment
1. Freeze dependent automations on affected key(s).
2. Mark entry as suspect in ops notes.
3. Notify on-call owner/admin with impact summary.

### Eradication
1. Remove or correct bad entry.
2. Reconcile full related namespace (not only single key).
3. Verify no secondary references still point to bad data.

### Recovery
1. Restore correct mapping value(s).
2. Re-enable dependent automations/services.
3. Execute verification checklist and store evidence.

### Post-incident
- Add 5WHY entry for systemic cause.
- Add prevention control (validation guard / approval policy / detector).
- Track follow-up task to closure.

## Multi-admin governance procedures

### Grant/revoke governance
- Use explicit approvals for admin grants/revokes.
- Record approver identity and rationale.
- Require verification readback after every governance mutation.

### Periodic audit
Cadence: weekly minimum.

Audit checklist:
- current admins + owner exported
- each admin has valid business justification
- stale admins revoked
- last 7-day mutation trail reviewed
- unresolved discrepancies escalated

## Evidence requirements
For each privileged operation, capture:
- operation type
- operator identity
- target identity/key
- before/after snapshot
- immutable reference (tx hash, log id, or change ticket)
- UTC timestamp

## Escalation matrix
- **P1 (active misuse / ownership compromise):** immediate owner + ops escalation, emergency revoke/rotation.
- **P2 (bad mapping with user impact):** contain in <30 min, reconcile and recover same day.
- **P3 (audit discrepancy, no active impact):** create task + fix within planned cycle.

## Verification gates (definition of done for this runbook)
- Procedures cover add/remove admin, owner rotation, link set/update/remove.
- Reconciliation and incident recovery steps are explicit.
- Multi-admin governance and audit responsibilities are explicit.
- Evidence model is clear enough for TASK_LOG referencing.
