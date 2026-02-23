# T396 — Telegram ingestion verification matrix + operator runbook

## Scope
Deterministic verification of Telegram ingest robustness using fixture replay and live polling checks, with explicit rollback and evidence capture templates.

## Preconditions
- `TELEGRAM_BOT_TOKEN` configured for live polling checks.
- SQLite DB reachable at `data/telegram/messages.db`.
- Ingest state path `data/telegram/ingest_state.json` writable.
- Scripts available:
  - `scripts/telegram_ingest.py`
  - `scripts/telegram_ingest_diagnostics.py`

## Verification matrix

| ID | Scenario | Input/Setup | Command | Expected result | Evidence to save |
|---|---|---|---|---|---|
| V1 | Fresh fixture replay inserts rows | Empty test DB + known fixture updates | `python3 scripts/telegram_ingest.py --updates-file <fixture.json> --db-path <db> --state-path <state>` | `inserted > 0`, `duplicate = 0`, no errors | command output + `SELECT COUNT(*)` + state JSON |
| V2 | Idempotent replay on same fixture | Re-run same fixture against same DB/state | same as V1 | `inserted = 0`, `duplicate >= previous inserted`, no drift in count | before/after row counts + output |
| V3 | Filter gates enforce drops | Fixture with blocked chat/sender/update types | same as V1 | `dropped > 0`; drop reasons visible in diagnostics | diagnostics JSON (`drop_reasons`) |
| V4 | Ordered checkpoint progression | Fixture with increasing update_id | ingest then inspect state | `last_update_id` equals max processed update_id | `ingest_state.json` snapshot |
| V5 | Live poll no-regression smoke | Safe bot chat with test message | `python3 scripts/telegram_ingest.py --once` then diagnostics | New row captured once, re-run does not duplicate | message row query + two consecutive outputs |
| V6 | Duplicate counter telemetry | Use controlled duplicate replay (from T395 pattern) | ingest + diagnostics | diagnostics reports deterministic duplicate count | diagnostics payload archived |

## Standard execution sequence (operator)
1. Prepare isolated test artifacts (fixture, temp DB, temp state path).
2. Run V1 and V2 back-to-back to validate base idempotency.
3. Run V3 to validate drop filters and reasons.
4. Run V4 to validate checkpoint semantics.
5. Run V6 to validate duplicate telemetry.
6. Run V5 in low-traffic window for live smoke.
7. Store evidence bundle under `artifacts/telegram-ingest/<UTC-stamp>/`.

## SQL checks
```sql
-- total rows
SELECT COUNT(*) AS total_rows FROM telegram_messages;

-- duplicates by update_id (must be zero)
SELECT update_id, COUNT(*)
FROM telegram_messages
GROUP BY update_id
HAVING COUNT(*) > 1;

-- latest ingestion window
SELECT update_id, chat_id, sender_id, text, received_at
FROM telegram_messages
ORDER BY update_id DESC
LIMIT 20;
```

## Rollback procedure
Use rollback when a verification step fails with suspected regression (schema mismatch, runaway duplicates, bad filter behavior).

1. **Freeze writes**: stop scheduled ingest trigger for Telegram lane.
2. **Backup current state**:
   - `cp data/telegram/messages.db data/telegram/messages.db.bak.<UTC>`
   - `cp data/telegram/ingest_state.json data/telegram/ingest_state.json.bak.<UTC>`
3. **Restore known-good artifacts** (last passing snapshot):
   - restore DB backup
   - restore ingest state backup
4. **Re-run V2 + V6 only** on fixture to confirm idempotency/duplicate telemetry recovered.
5. **Re-enable writes** and run one live smoke (V5).
6. Record incident link + blocker dependency in `TASK_LOG.md` if external fix still required.

## Failure classification
- **F1 Duplicate drift**: duplicate count increases unexpectedly on replay.
- **F2 Checkpoint regression**: `last_update_id` not monotonic.
- **F3 Filter regression**: blocked inputs inserted instead of dropped.
- **F4 Live capture gap**: known test message absent after ingest.

## Evidence template (copy/paste)
```markdown
### Telegram ingest verification run
- UTC: <timestamp>
- Operator: <name>
- Build/commit: <sha>
- Fixture(s): <path>
- DB path: <path>
- State path: <path>

Results:
- V1: pass/fail (<notes>)
- V2: pass/fail (<notes>)
- V3: pass/fail (<notes>)
- V4: pass/fail (<notes>)
- V5: pass/fail (<notes>)
- V6: pass/fail (<notes>)

Metrics:
- inserted=<n>
- duplicate=<n>
- dropped=<n>
- last_update_id=<id>

Artifacts:
- stdout: <path>
- diagnostics json: <path>
- sql output: <path>
- state snapshot: <path>

Rollback needed: yes/no
- if yes, snapshot restored: <paths>
- post-rollback smoke: pass/fail
```

## Done criteria for this runbook
- Matrix covers insert/idempotency/drop/checkpoint/live/telemetry paths.
- Rollback is executable and bounded.
- Evidence template is sufficient for audit + incident linkage.
