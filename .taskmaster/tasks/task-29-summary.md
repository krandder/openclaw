# T29 — Duplicate/confused Telegram updates (RCA + fixes)

## Symptoms
- Kas received duplicate/confusing progress messages (repeats with no delta; overlapping crons; mixed announce vs direct sends).

## Root causes (observed)
1. **Multiple cron jobs** could send to Kas for “progress/digest” paths (worker, progress ping, task digest, WhatsApp digest, GTD check-in).
2. Some jobs used **cron delivery announce** (gateway-side) rather than a single explicit message path.
3. No shared **idempotency/dedup gate**, so retries/parallelism could emit duplicates.

## Fixes implemented
- Introduced **file-based outbound dedup** gate: `scripts/outbound_dedup.py`.
  - Each Telegram-facing cron writes its summary to `/tmp/cron_out.txt` then runs dedup with a window.
  - If dedup returns `NO_SEND`, the job outputs `NO_REPLY` and does not send.
- Migrated Kas-facing crons to **explicit `message(... silent=true)` delivery**.
  - Set `delivery.mode=none` for Kas-facing cron jobs to prevent gateway announce duplicates.
- Added **delta-only digest** for tasks: `scripts/task_digest_delta.py` persists hash state so unchanged state yields `NO_REPLY`.
- Audited remaining cron inventory and migrated the last Kas-facing announce job (544fc9bb) to the same pattern.

## Evidence
- Cron audit notes: `.taskmaster/tasks/t29-cron-audit.md`
- Cron inventory snapshot: `.taskmaster/tasks/t29-cron-list.json`
- Dedup script: `scripts/outbound_dedup.py`
- Digest delta reporter: `scripts/task_digest_delta.py`

## What remains / follow-ons
- **Session routing audit** (T34) to ensure only the canonical session emits routine updates.
- **Single canonical reporter** (T32) to ensure only one routine progress job can speak.
- **Idempotency keys** productization (T33) + UX spec/tests (T35).
