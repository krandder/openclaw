# Runbook — Applying controls without spamming (anti-noise)

This runbook is a practical checklist for implementing prevention/detection/recovery controls (5-Whys) and operational guardrails **without** creating message storms or repetitive pings.

It is written for OpenClaw cron jobs, worker loops, and any component that can emit user-facing messages.

## Principles

1. **Default to silence**: if there is no actionable delta, output `NO_REPLY`.
2. **One canonical reporter**: only one job should send routine progress (others disabled or `delivery.mode=none`).
3. **Idempotency everywhere**: every potentially-retried emitter must use an idempotency/dedup gate.
4. **Rate limits are safety rails**: cap routine sends per target/window.
5. **Block on external dependencies**: if progress depends on a human/secret/3rd-party event, transition task to `blocked` after 2 repeats and stop retry churn.

## Control checklist (copy/paste)

When you add a new scheduled job or message emitter:

### A) Delta-only gate
- [ ] Define what “delta” means (state change, new evidence file, new count, new log signature).
- [ ] Persist a fingerprint of the last sent delta (hash) in a state file.
- [ ] If fingerprint unchanged → emit `NO_REPLY`.

Recommended implementation:
- Use `scripts/task_digest_delta.py` pattern for digests.

### B) Wrapper/noise guard
Many schedulers inject wrapper prompts that look like “Task worker…” but contain no new info.

- [ ] Run output through `scripts/reminder_wrapper_guard.py` before sending.
- [ ] If guard says “wrapper-only/no-action” → `NO_REPLY`.

### C) Idempotency / dedup
Cron runs can retry or overlap; two near-identical messages should collapse into one.

- [ ] Use `scripts/outbound_dedup.py` **before** any `message(send)`.
- [ ] Prefer a **semantic delta key** rather than full message text.

Patterns:
- `--delta-file /tmp/cron_delta.txt` containing a stable string like `task:T45 status:in-progress step:runbook_v1`.
- Window guidance:
  - Routine pings: 300–900s
  - Daily digests: 3600s+

### D) Rate limiting
- [ ] Apply `scripts/rate_limit.py` with a per-target key.
- [ ] Choose a max-per-window consistent with `docs/cron-cadence-rate-limits.md`.

Example:
- key: `telegram:<chat_id>:routine`
- max: `6` per `3600` seconds

### E) Structured format lint (when you *do* speak)
- [ ] For progress updates, enforce `docs/progress-updates-spec.md` structure.
- [ ] Run `scripts/progress_update_lint.py` as a gate.
- [ ] Evidence must reference a concrete artifact (file path, log line/time, command output).

### F) External-dependency blocking
If acceptance requires something you can’t do from the host:

- [ ] Record the dependency **once** (exact instruction).
- [ ] On the 2nd consecutive run with same blocker signature:
  - open/update a 5-Whys incident
  - set task to `blocked`
  - stop retries; continue next runnable task

## Anti-loop guardrails for group bots
If a bot can read groups:

- Fail-closed behavior in groups unless allowlist explicitly permits.
- Ignore other bots by default.
- Require explicit mention/command or a turn-ownership token.
- Always have a hard rate-limit and dedup gate.

(See: `docs/meeting-hall-bots-protocol.md`.)

## Quick validation steps

Before enabling a new routine emitter:

1. **Dry run** the generator to confirm it outputs `NO_REPLY` when unchanged.
2. Force two parallel runs (or re-run quickly) and confirm dedup suppresses duplicates.
3. Confirm rate limit denies excess sends.
4. Confirm the “send path” uses `delivery.mode=none` and `message(silent=true)` for routine updates.

## References
- Progress update spec + lint: `docs/progress-updates-spec.md`, `scripts/progress_update_lint.py`
- Dedup: `scripts/outbound_dedup.py`
- Rate limit: `scripts/rate_limit.py`, `docs/cron-cadence-rate-limits.md`
- Wrapper guard: `scripts/reminder_wrapper_guard.py`
- Recurrence guard policy: `docs/recurrence-guard.md`
- Incident process: `5WHY.md`, `references/incident-template.md`
