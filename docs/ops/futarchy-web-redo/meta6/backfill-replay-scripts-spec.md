# WEBREDO-M6-08 — Backfill and Replay Scripts Spec (indexing gaps)

Task: T708  
Parent: T601 (META-6)  
Status: Execution-ready  
Date: 2026-03-03  
Owner: coder

## 1) Objective

Define deterministic backfill/replay script requirements for recovering indexing gaps safely and reproducibly.

Scope:
- replay window controls and idempotency rules,
- integrity verification after replay,
- operator safety checks, rollback, and escalation workflow.

Non-goals:
- replacing primary indexing architecture,
- ad-hoc manual DB edits outside controlled scripts,
- non-audited emergency hotfix procedures.

---

## 2) Replay window controls and idempotency rules (required)

### 2.1 Canonical replay modes

Supported modes:
- `WINDOWED_REPLAY` (explicit start/end)
- `CHECKPOINT_TO_HEAD` (from known checkpoint)
- `GAP_AUTO_DETECT` (derived missing segments)
- `DRY_RUN` (no writes, full planning + validation)

### 2.2 Replay window parameters

Required controls:
- `fromBlock` / `toBlock` OR `fromTs` / `toTs`
- `maxWindowSize` (blocks/events)
- `batchSize`
- `parallelism`
- `replayPolicyVersion`

Rules:
- window boundaries are inclusive and deterministic,
- script must reject ambiguous mixed boundary inputs,
- hard cap prevents oversized unsafe replays.

### 2.3 Gap segmentation policy

For large windows:
- split into deterministic segments (`segmentId`, fixed span),
- execute segments in canonical ascending order unless resume logic applies,
- segment boundaries logged and replayable.

### 2.4 Idempotency key contract

Every replay run must compute:
- `replayRunId`
- `idempotencyKey = hash(sourceChain + indexType + windowBounds + policyVersion + targetDatasetVersion)`

Rules:
- repeated run with same key must not duplicate writes,
- re-running completed segment with same key is no-op or verify-only,
- idempotency checks are required before each write batch.

### 2.5 Write semantics

Allowed write strategies:
- deterministic upsert by canonical primary key,
- append-only event log with dedupe guard,
- merge strategy must be policy-versioned.

Prohibited:
- blind delete/reinsert without snapshot/rollback guard,
- non-deterministic conflict resolution.

### 2.6 Resume and restart behavior

On interruption:
- persist last committed segment + batch cursor,
- resume from last safe commit point,
- never replay partially committed batch without idempotency verification.

### 2.7 Replay execution metadata

Each batch records:
- `replayRunId`
- `segmentId`
- `batchId`
- source block/time range
- input count / written count / skipped count
- checksum summary

---

## 3) Integrity verification after replay (required)

### 3.1 Verification phases

Run post-replay verification in phases:
1. schema and constraint validation,
2. count and coverage reconciliation,
3. deterministic checksum/hash validation,
4. cross-source consistency spot-checks.

### 3.2 Coverage reconciliation

Required checks:
- expected block/time coverage fully present,
- no unintended overlaps/gaps after replay,
- entity cardinalities within expected bounds.

### 3.3 Deterministic checksum policy

Compute and compare checksums for:
- per-segment canonical key sets,
- aggregate state hashes per window,
- optional row-level rolling hash for critical datasets.

Checksum mismatches must be classified and surfaced with exact range.

### 3.4 Consistency checks

Compare replayed data against authoritative references:
- chain-derived checkpoints,
- trusted subgraph snapshots,
- prior known-good snapshots.

Mismatch classes:
- `MINOR_ORDERING_DIFF`
- `MISSING_RECORD`
- `DUPLICATE_RECORD`
- `VALUE_MISMATCH`
- `HASH_MISMATCH_CRITICAL`

### 3.5 Verification result contract

Output fields:
- `verificationStatus` (`pass|pass_with_warning|fail`)
- `mismatchSummary[]`
- `affectedSegments[]`
- `integrityScore`
- `requiresRollback` (bool)

### 3.6 Publish gating

Replay results are publishable only when:
- verificationStatus is `pass` or approved `pass_with_warning`,
- no critical mismatch remains unresolved,
- operator acknowledgment exists when warnings are accepted.

Fail-closed publish rule:
- if verification artifacts are incomplete/unreadable, status MUST be treated as `fail` and publication blocked (`REPLAY_VERIFICATION_FAILED`).

---

## 4) Operator safety checks and rollback (required)

### 4.1 Preflight safety checks

Before execution require:
- dry-run plan output reviewed,
- target environment confirmation (prod/staging explicit),
- backup/snapshot availability verified,
- concurrency lock acquired for target dataset,
- incident lock check (block if active critical incident).

### 4.2 Guardrails during execution

- enforce max runtime and max error-rate circuit breaker,
- pause on repeated critical batch failures,
- prohibit concurrent overlapping replay runs on same index domain.

### 4.3 Rollback strategy classes

- `SNAPSHOT_RESTORE` (preferred for broad corruption)
- `SEGMENT_UNDO` (revert affected deterministic segments)
- `FORWARD_FIX_REPLAY` (when safe and approved)

Rollback must be selected by mismatch severity and blast radius.

### 4.4 Rollback triggers

Trigger rollback when:
- verificationStatus=`fail` with critical mismatch,
- duplicate amplification beyond threshold,
- integrity hash mismatch on critical datasets,
- operator abort due to unsafe behavior.

### 4.5 Escalation workflow

Escalate when:
- rollback unavailable or fails,
- repeated replay failures exceed threshold,
- suspected systemic data corruption.

Escalation payload includes:
- replayRunId
- window/segment ranges
- mismatch classes and counts
- rollback attempts and outcomes
- impacted services and user-facing impact level

### 4.6 Operator UX and approvals

- irreversible actions require explicit typed confirmation,
- prod replay/rollback requires dual-approval policy (if configured),
- all operator actions must be audit-logged with actor + reason.

---

## 5) Error taxonomy

Canonical error codes:
- `REPLAY_WINDOW_INVALID`
- `REPLAY_IDEMPOTENCY_CONFLICT`
- `REPLAY_BATCH_WRITE_FAILED`
- `REPLAY_VERIFICATION_FAILED`
- `REPLAY_ROLLBACK_REQUIRED`
- `REPLAY_ROLLBACK_FAILED`
- `REPLAY_ESCALATION_REQUIRED`

Each error includes:
- `errorCode`
- `replayRunId`
- `segmentId`/`batchId` (if applicable)
- `severity`
- `recommendedAction`

---

## 6) Auditability and observability

Required events:
- `replay_started`
- `replay_segment_completed`
- `replay_batch_failed`
- `replay_verification_completed`
- `replay_rollback_started`
- `replay_rollback_completed`
- `replay_escalation_triggered`

Required dimensions:
- indexDomain
- replayMode
- windowSize
- batchSize
- idempotencyKey
- verificationStatus
- rollbackStrategy

---

## 7) Validation scenarios

1. Same window replayed twice:
   - second run is idempotent no-op/verify-only.
2. Interrupted replay resumes:
   - resumes from last committed batch without duplication.
3. Coverage gap replay:
   - all missing segments filled, checksums pass.
4. Critical hash mismatch after replay:
   - rollback trigger activates and escalation payload emitted.
5. Dry-run in production target:
   - no writes, full plan and safety checks logged.

---

## 8) Acceptance mapping

- **Replay window controls and idempotency rules** → Section 2 defines replay modes, window controls, segmentation, idempotency keys, and resume semantics.
- **Integrity verification after replay** → Section 3 defines verification phases, reconciliation/checksum policy, mismatch classes, and publish gating.
- **Operator safety checks and rollback** → Section 4 defines preflight/guardrails, rollback classes/triggers, escalation workflow, and operator approvals.
