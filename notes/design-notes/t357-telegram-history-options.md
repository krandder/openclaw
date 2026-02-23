# T357 — Telegram group history retrieval options (Ie/Jose)

Date: 2026-02-18 (UTC)

## Goal
Read existing Telegram group history when current OpenClaw session ingestion misses prior messages, and pick the fastest production-safe path to unblock T30.

## Options ranked

### 1) Telegram user export + deterministic importer (Recommended fastest path)
- **What**: Use Telegram Desktop account export (JSON/HTML) for target group, ingest into a local normalized store (`data/telegram-history/`) with an idempotent importer, and expose read/search via internal script.
- **Effort**: **Low-Medium** (0.5–1.5 days).
- **Security/Privacy**: **Medium** risk; exported archives are sensitive at rest. Mitigate with strict file perms, optional encryption-at-rest, and retention policy.
- **Reliability**: **High** for historical backfill snapshots; not real-time unless repeated exports.
- **Pros**: Deterministic, no API uncertainty, immediate unblock for historical analysis.
- **Cons**: Manual export step; not continuous by default.

### 2) MTProto user-client ingestion daemon (Telethon/Pyrogram)
- **What**: Run a user-authorized MTProto client to fetch message history and optionally tail new messages into local storage.
- **Effort**: **Medium-High** (2–4 days including hardening).
- **Security/Privacy**: **Higher** operational sensitivity (user session keys, long-lived credentials).
- **Reliability**: **High** once stabilized; supports deep history + near-real-time sync.
- **Pros**: Full control and continuous ingestion.
- **Cons**: More compliance/credential handling burden; needs careful rate-limit/session management.

### 3) Forwarding bridge to a dedicated ingest channel
- **What**: Forward relevant historical chunks/new messages into a dedicated bot-observed channel/chat for normalized capture.
- **Effort**: **Low** (hours) for setup.
- **Security/Privacy**: **Medium** (data duplication across chats).
- **Reliability**: **Medium** (depends on forwarding discipline; weak for complete backfill).
- **Pros**: Quick for selective capture.
- **Cons**: Not complete/authoritative; manual friction.

### 4) Bot API-only history retrieval
- **What**: Attempt to rely solely on Bot API message updates/history behavior.
- **Effort**: **Low** to try, but poor payoff.
- **Security/Privacy**: **Low-Medium**.
- **Reliability**: **Low** for deep backfill.
- **Pros**: Simple architecture.
- **Cons**: Fundamentally limited for prior history not delivered to bot.

## Recommendation
- **Phase 1 (immediate unblock)**: Implement **Option 1** (desktop export + importer). It is the shortest path to reliable historical visibility for T30.
- **Phase 2 (if continuous ingestion needed)**: Add **Option 2** (MTProto daemon) with strict secret/session controls and monitoring.

## Concrete implementation plan
1. Create importer script: `scripts/telegram_history_import.py` (idempotent by `chat_id+message_id`).
2. Storage schema: `data/telegram-history/messages.jsonl` + `index.json` (chat/date boundaries).
3. Add query helper: `scripts/telegram_history_query.py --chat <id> --from --to --q`.
4. Add runbook: `docs/telegram-history-backfill.md` (export steps, sanitize, import, verify, retention).
5. Verification: sample 3 known messages from export appear in query output with original timestamps/authors.

## Go/No-go criteria
- GO when importer reproduces known historical slices deterministically and query latency is acceptable (<2s for typical query windows).
- NO-GO for production continuous mode until credential/security controls are documented and reviewed (for MTProto path).
