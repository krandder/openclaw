# Proposal 22 — Recommendation & Phased Execution Plan

Date: 2026-02-18 (UTC)  
Task: T372  
Inputs: `docs/proposal22-current-state.md`, `docs/proposal22-alternatives-scorecard.md`

## Recommendation (decision)
Adopt **Alternative B: deterministic guardrails + automation wrapper with manual authorization gate**.

Why:
- Highest weighted score (4.50/5) in the alternatives analysis.
- Preserves explicit governance control for settlement.
- Removes brittle ad-hoc manual sequencing by enforcing machine-checked preflight.

## Scope of the execution wrapper
One command (or one workflow trigger) that performs:
1. **Preflight checks (fail-fast, no side effects)**
2. **Dry-run output** (operator-readable execution plan)
3. **Manual authorization checkpoint** (recorded approver + timestamp)
4. **Guarded live execution**
5. **Post-run verification + immutable evidence log**

## Deterministic preflight checks (must pass)
For proposal `22`:
- `status == closed`
- `settlementStatus == unsettled`
- `marketMode == futarchy-ready`
- Bond summary present and internally consistent (`forTotal`, `againstTotal`, `netSignal`)
- Required proposal/bond/activity endpoints all reachable in same run
- Snapshot timestamp and request IDs captured for auditability

If any check fails: **abort** with explicit error class and no writes.

## Phased rollout

### Phase 0 — Dry-run only (no writes)
- Implement/readiness-check wrapper that only fetches and validates state.
- Emit structured JSON + human summary.
- Acceptance for phase: 5 consecutive dry-runs with identical interpretation of the same snapshot.

### Phase 1 — Shadow execution
- Run wrapper alongside current manual process for at least 3 settlement candidates.
- Compare operator decisions vs wrapper recommendation.
- Acceptance for phase: 100% match on proceed/abort decision and key evidence fields.

### Phase 2 — Guarded live
- Wrapper performs execution path after manual authorization token/flag.
- Mandatory post-run verification against API state.
- Acceptance for phase: successful execution + expected post-state + complete evidence artifact.

### Phase 3 — Operational hardening
- Add metrics/alerts for preflight failures, abort reasons, execution latency, and post-check mismatches.
- Add runbook for incident response and safe fallback to manual mode.

## Rollback triggers (immediate fallback to manual-only)
- Any invariant mismatch between preflight snapshot and post-run state
- Missing evidence artifact (preflight or post-check)
- Endpoint inconsistency/time-skew leading to contradictory state in one run
- Unknown status/market mode values not in allowlist
- Two consecutive aborted runs with non-transient preflight errors

Rollback action:
- Disable live wrapper path.
- Keep dry-run diagnostics enabled.
- Open/update incident entry and require operator review before re-enable.

## Risks and mitigations
- **Risk:** stale reads / race between preflight and execution.  
  **Mitigation:** require max staleness window and re-check critical fields immediately before execute.
- **Risk:** hidden admin-only state not surfaced by current API.  
  **Mitigation:** explicit allowlist of required fields; abort on ambiguity.
- **Risk:** over-trust in automation.  
  **Mitigation:** retain manual authorization gate until reliability SLO is met.

## Success criteria (measurable)
- Preflight false-positive proceed rate: **0** over shadow window.
- Decision parity (shadow vs operator): **100%** over defined sample.
- Live run evidence completeness: **100%** (preflight + auth + execution + post-check artifacts).
- Incident rate from wrapper-caused errors: **<= 1 per 20 runs** before considering broader automation.

## Concrete next actions
1. Implement `proposal22_settle_wrapper` preflight module with strict schema validation.
2. Define authorization record format (`approver`, `approvedAt`, `reason`, `snapshotHash`).
3. Add structured evidence output file contract (JSON + concise markdown summary).
4. Execute Phase 0 dry-runs and collect baseline evidence.
5. Decide Phase 1 entry only after Phase 0 acceptance criteria are met.
