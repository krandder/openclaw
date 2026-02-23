# Context Guardian v2 (Hermes) — design draft

Goal: keep Telegram-facing Hermes stable and cheap by proactively controlling context growth and high-churn message ingestion.

## Principles
- Deterministic gating first; LLM only when needed.
- Prefer trimming/compaction over model escalation.
- Avoid noisy user-visible output: only alert on real risk (near-limit / degraded behavior).

## Signals to track (per sessionKey)
- `tokenEstimate` (approx): rolling estimate of prompt+history size.
- `messageCount` and `historyChars`.
- `lastCompactionAt` + `compactionCount24h`.
- `lastHardResetAt`.
- `cooldownUntil` for any heavy operation.

## Threshold policy (defaults)
- **Warn**: tokenEstimate > 60% of model context.
  - Action: mark session `warn=true`; prefer smaller summaries; avoid attaching large files.
- **Compact**: tokenEstimate > 75%.
  - Action: run compaction job (extract last N actionable items + durable memory updates; keep last K user turns verbatim).
- **Emergency**: tokenEstimate > 90%.
  - Action: hard-trim to last K turns + pinned summary; disable background digests for that session for 15m.

## Cooldowns
- Compaction at most once per 30 minutes per session.
- Emergency hard-trim at most once per 6 hours per session.

## Integration points
1. **HEARTBEAT / Task worker**
   - Before heavy reads (TASK_LOG scan, long docs), check guard state.
2. **Telegram-facing main session probe**
   - Use `scripts/context_guardian_probe.py orchestrator-main --quiet` to estimate context from on-disk JSONL and update `data/context_guardian/state.json`.
3. **Telegram ingress (high churn)**
   - Apply TTL cache and soft-trim limits (ties into T127).
4. **Cron jobs**
   - Any agentTurn cron should refuse to run if session is in emergency mode unless it is a safety alert.

## Data model (proposed)
- `data/context_guardian/state.json`
  - keyed by sessionKey:
    - `tokenEstimate`, `historyChars`, `warnLevel` (CLEAR/WARN/COMPACT/EMERGENCY)
    - timestamps + cooldowns
    - last summary pointer

## Implementation plan
- Phase A: implement a deterministic estimator + state file + CLI (`scripts/context_guardian.py check` + cooldown).
- Phase B: add probes/wiring:
  - `scripts/context_guardian_probe.py` for common sessions (start with orchestrator main).
  - integrate probes into heavy crons/worker before expensive reads.
- Phase C: wire compaction/trim actions + add dashboard panel (optional).

### Phase C (initial): soft-trim action (manual / deterministic)
When a session is stuck in COMPACT/EMERGENCY and needs immediate relief, use:

- `scripts/session_soft_trim.py --session-id <SESSION_ID> --keep-lines 2000` (dry-run)
- `scripts/session_soft_trim.py --session-id <SESSION_ID> --keep-lines 2000 --apply` (apply + timestamped .bak)

Notes:
- This trims only the JSONL transcript (keeps last N lines) and writes a backup.
- It intentionally does **not** edit sessions.json metadata.

## Phase C (enforcement): automatic soft-trim (deterministic)

When the session transcript itself becomes large (even if model context is still OK),
we can apply a conservative **soft-trim**:
- Keep the last N JSONL lines (tail)
- Write a timestamped backup next to the original JSONL
- Enforce cooldowns to avoid thrashing

Script:
- `scripts/context_guardian_enforce.py`
  - Targets `agent:orchestrator:main` only
  - Acts only when:
    - context_guardian level is COMPACT/EMERGENCY **and**
    - JSONL size >= 2MB (default)

Typical usage:
- Dry-run (safe): `scripts/context_guardian_enforce.py`
- Apply: `scripts/context_guardian_enforce.py --apply`

Cooldown defaults:
- COMPACT: at most once per 30 minutes
- EMERGENCY: at most once per 6 hours

## Acceptance
- No repeated timeouts caused by oversized context.
- When hitting Compact/Emergency thresholds, behavior degrades gracefully without spam.
- Transcript trimming is deterministic, audited (via backups), and cooldown-protected.
