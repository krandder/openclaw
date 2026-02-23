# Cron cadence + rate limiting policy (T38)

Goal: prevent message storms and bot spam while keeping critical alerts timely.

## Definitions
- **Routine update**: progress pings, task digests, daily check-ins.
- **Critical alert**: outage/security/urgent action; should bypass routine rate limits.
- **Emitter**: any cron/job that might send a message to Kas (Telegram).

## Cadence policy
1. **One canonical routine progress reporter**
   - Only **one** cron should send routine progress updates (currently ef5d92b1).
   - Any other job must be disabled or NO_REPLY unless it is a distinct digest (e.g., daily WhatsApp followups).

2. **Routine progress ping frequency**
   - Target: every 60s is acceptable **only if** delta-only + dedup + rate-limit gate are present.
   - If delta-only is not guaranteed, set to >= 5 minutes.

3. **Digests**
   - Daily digests: once per day.
   - Optional “catch-up” digest: at most 1 per 6h.

## Rate limiting controls
### A) Per-recipient routine limiter (hard cap)
- Key: `telegram:<recipientId>:routine`
- Cap: **max 6 per hour** (1 per 10 minutes average).

### B) Per-job limiter (safety net)
- Key: `cron:<jobId>`
- Cap: **max 2 per 10 minutes**.

### C) Per-thread limiter (when threads are used)
- Key: `telegram:<recipientId>:thread:<threadId>`
- Cap: **max 3 per hour**.

## Implementation
Use `scripts/rate_limit.py` as a gate in cron payloads **before** `message(action=send, ...)`.

Example:

```bash
python3 scripts/rate_limit.py \
  --key "telegram:1129753305:routine" \
  --max 6 \
  --per-seconds 3600 \
  --state /tmp/openclaw_rate_limit.json \
  || exit 0

# then send message
```

Notes:
- `rate_limit.py` exit=10 means DENY; cron should treat as NO_REPLY (exit 0) to avoid retries.
- Critical alerts should use a different key or bypass the gate.

## Verification
- Simulate burst: run limiter 20x in <1h → only first 6 allowed.
- Confirm that routine reporters never exceed caps even during retries/timeouts.
