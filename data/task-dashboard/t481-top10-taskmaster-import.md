# T481 Taskmaster Import Draft — Top 10 Dashboard Improvements

Parent: T481
Generated: 2026-02-20 UTC

1) [high] Dashboard public-safe read-only verification host alias
- Description: Provide an externally reachable, read-only dashboard host alias compatible with browser-tool checks.
- Acceptance: Browser tool can load dashboard and run deterministic UI probes without internal-IP rejection.

2) [high] Task detail persistent back-link with return context
- Description: Ensure `/tasks/<id>` always exposes a back link to dashboard and respects `from` context.
- Acceptance: Runtime probes show back-link present and `from` navigation works.

3) [high] Edge route health tile (DNS + Access markers)
- Description: Add UI health tile for critical public routes indicating DNS resolution and Access-gate state.
- Acceptance: Tile deterministically surfaces `dns_unresolved` and `cloudflare_access_gate` states.

4) [medium] No-spin dispatch reason visibility
- Description: Expose why dispatcher skipped a task and which fallback was selected.
- Acceptance: UI shows reason code and selected fallback task id/title.

5) [medium] Task acceptance checklist panel
- Description: Render checklist from testStrategy + recent evidence to prevent premature done transitions.
- Acceptance: Unmet acceptance criteria are visible before status set to done.

6) [medium] One-click route probe actions in task view
- Description: Add deterministic probe actions (DNS/curl/marker) directly in `/tasks/<id>`.
- Acceptance: Action emits artifact and TASK_LOG line with reasonCode.

7) [medium] Blocker payload validation UX
- Description: Enforce blockerType/retryAfterSec schema in dashboard controls.
- Acceptance: Invalid blocked payloads are rejected client-side and server-side.

8) [low] Evidence delta viewer
- Description: Show diff between latest two evidence entries for faster review.
- Acceptance: Task view highlights newly added facts/tokens.

9) [low] Served-instance freshness marker
- Description: Display running instance freshness/build marker to detect stale reloads.
- Acceptance: Operators can confirm page served by latest process.

10) [low] Mobile compact task navigation/actions
- Description: Improve `/tasks` action layout for 390px viewport.
- Acceptance: No horizontal overflow; primary actions remain visible.
