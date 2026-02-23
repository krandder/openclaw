# T481 Draft — Dashboard Top-10 Improvement Backlog

Date: 2026-02-20 UTC
Scope: `/` and `/tasks/<id>` operator workflows, observability, reliability, navigation, and execution clarity.

## Prioritization rubric
- P0: blocks core operator action or causes incorrect state interpretation
- P1: materially slows triage/throughput
- P2: quality/polish with measurable but non-blocking impact

## Top-10 candidate tasks (draft)
1. **P0 — Public-safe operator view profile**
   - Add dedicated externally reachable read-only host alias for browser-tool-compatible verification.
   - Acceptance: dashboard browser-tool checks can run without internal-IP block.

2. **P0 — Task detail back-link runtime guarantee**
   - Ensure `/tasks/<id>` always shows persistent “Back to dashboard” + `from` return context.
   - Acceptance: runtime HTML probe passes after deploy/restart, not only source-level.

3. **P0 — Edge publication health panel (DNS + Access gate)**
   - Add dashboard tile for route health (DNS resolution + Access redirect detection for critical paths).
   - Acceptance: flags `dns_unresolved` and `access_gate` deterministically.

4. **P1 — Lane selection churn suppressor visibility**
   - Explain `no_spin_consecutive_selected` decisions inline for operators.
   - Acceptance: each skip includes reason and next selected task in UI.

5. **P1 — Task acceptance checklist widget**
   - Show per-task done-gate checklist derived from testStrategy + recent evidence lines.
   - Acceptance: one-click view of unmet criteria before status transition.

6. **P1 — Route probe action buttons for URL tasks**
   - Add deterministic probe actions (DNS, curl, marker detection) from task detail page.
   - Acceptance: click action writes evidence artifact + TASK_LOG line.

7. **P1 — Sticky blocker taxonomy controls**
   - Structured blocker UI with required `blockerType` and optional `retryAfterSec` validation.
   - Acceptance: cannot submit invalid blocked payload shape.

8. **P2 — Session/task evidence diff viewer**
   - Compare latest two evidence entries and highlight newly added facts.
   - Acceptance: operator sees delta-focused view with timestamps.

9. **P2 — Dashboard restart/reload freshness indicator**
   - Show app build hash / source mtime and current served instance age.
   - Acceptance: operators can detect stale process after code edits.

10. **P2 — Mobile compact navigation controls**
    - Improve narrow-screen controls for `/tasks` navigation and action buttons.
    - Acceptance: no horizontal overflow on 390px viewport.

## Next step
Convert this draft into Taskmaster child tasks with acceptance criteria and dependency links.
