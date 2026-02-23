# Task Dashboard / Session Debugging Summary (2026-02-19)

## What I changed

### 1) Reasoning config (high) across key agents/subagents
Updated OpenClaw config and restarted so high-thinking is applied broadly (defaults + orchestrator/main overrides).

## 2) Dashboard session readability improvements
In `scripts/task_dashboard_server.py` (`/api/session/view`):
- Added human-readable timeline lines for:
  - user/assistant messages
  - `assistant.toolCall` entries
  - tool call args
  - prompt-like fields extracted from tool arguments (`prompt/message/task/query/text/command`)
  - `toolResult` with exit/error/output details
- Removed `stopReason` lines (per request).
- Kept raw JSONL view available for exact audit.

## 3) `/tasks/<id>` URL behavior
Adjusted `/tasks/<id>` handling so the URL stays simple and stable while still showing the associated session.
- No redirect to long `/api/session/view?...` URL in browser address bar.
- The session viewer is embedded in-page.

## 4) Session ID + context on `/tasks/<id>`
Added top panel on `/tasks/<id>` to show:
- full Session ID (`sessionKey`)
- mapped `sessionFile`
- initial context (first user message found in session)

## 5) Explicit task-marker diagnostics
Added detection panel on `/tasks/<id>`:
- `FOUND/NOT_FOUND` for explicit task markers in scanned session messages
  - markers: `T<id>`, `task <id>`, `lanePath ... T<id>`
- first matching excerpt when found
- clear message when not found

## 6) Service restarts
After each dashboard/server change, restarted:
- `task-dashboard.service`
- verified active after restart

---

## What we discovered while debugging Task 436

Using the mapped session for T436:
- session: `agent:orchestrator:cron:a79546d4-b303-4bf5-938b-b972a6b2ebeb:run:63f362d3-3f0a-40ba-bf0b-b090c2e5f4bc`
- file: `/home/ubuntu/.openclaw/agents/orchestrator/sessions/63f362d3-3f0a-40ba-bf0b-b090c2e5f4bc.jsonl`

Observed sequence:
1. Worker receives generic cron/worker policy prompt.
2. Runs guard scripts (`task_timebox_guard.py`, `safe_mode_guard.py`) -> `NO_REPLY`.
3. Ends with `NO_REPLY` without explicit selected-task evidence.

Implication:
- In this run, there was no explicit in-session proof that the model selected/worked `T436`, even though mapping points to that session.

---

## Current status
- Dashboard/session observability is significantly improved.
- URL/session UX is improved.
- Core remaining gap identified: make task selection evidence explicit and invariant (e.g., guaranteed `SELECTED_TASK: T###` event per actionable run).
