# Telegram org proposal (channels/groups) + anti-loop rules

Goal: make comms readable and reliable, while keeping bot noise low and avoiding bot loops.

## Problems this solves
- Mixed signals: ops chatter, status updates, and product discussion end up in the same place.
- Bots may respond in the wrong venue, or require @mentions inconsistently.
- Broadcasts get missed or duplicated when multiple bots/agents post.

## Proposed structure (minimal, 3 surfaces)

### 1) **Kas DM (private)**
**Purpose:** high-signal personal assistant interface.
- Bot(s): Hermes only.
- Content: reminders, summaries, decisions, urgent alerts.
- Posting rules: only Hermes; no other bots.

### 2) **Status Updates (low-noise broadcast group)**
**Purpose:** a single readable feed of automation results.
- Members: Kas + (optionally) Jose + anyone who needs visibility.
- Bots: Hermes only (and only via the canonical progress reporter).
- Content:
  - Task deltas (Taskmaster)
  - Health alerts (only WARN/CRITICAL)
  - Scheduled digests (e.g., daily/weekly)
- Posting rules:
  - Delta-only. If no change: NO message.
  - Silent by default.
  - No conversational replies here.

### 3) **Ops / Meeting Hall (discussion group)**
**Purpose:** humans talk; bots may assist but must not spam.
- Members: broader team.
- Bots:
  - Hermes: allowed to answer direct questions / explicit triggers.
  - Other bots: only if explicitly needed.
- requireMention policy:
  - Humans: no mention required.
  - Bots: **mention required** (default) to prevent “ambient” bot replies.

## Anti-loop / de-noising rules
1. **Single writer per feed:** Only one bot identity posts status updates.
2. **No bot-to-bot conversation:** bots must ignore messages authored by bots (or tagged as bot).
3. **Venue separation:**
   - Status Updates group: no replies; no threads; only announcements.
   - Ops group: only respond when mentioned or when a pinned “/help” style command is used.
4. **Idempotency + dedup:** all automated posts use a stable dedup key (already implemented).
5. **Safety valve:** if consecutive errors >= 3 for any cron, auto-degrade to minimal output and escalate once.

## Implementation checklist (OpenClaw)
### A) Create / identify the groups
- [ ] Create new Telegram group: **“Hermes — Status Updates”**.
- [ ] Capture its `chat_id` using one of:
  - Send any message in the new group, then run:
    - `python3 scripts/telegram_chat_id_helper.py --poll 30`
    - (it prints `chat_id=...` for any new chats seen by the bot)
  - Or add a third-party ID bot to the group (e.g., @getidsbot / @rawdatabot) and copy the numeric chat id.
  - Or (fallback) send `@azhermes_bot ping` and check the helper output above.

### B) Update OpenClaw Telegram allowlist + mention policies
Current config shows 2 groups already allowlisted:
- `-1003747485194` requireMention=false (test group)
- `-5270769777` requireMention=true

Target end-state:
- Status Updates group: `requireMention=false`
- Ops/Meeting Hall + any discussion groups: `requireMention=true`

Concrete patch (conceptual):
- Add `channels.telegram.groups[<STATUS_UPDATES_CHAT_ID>] = { requireMention:false }`
- Ensure any other groups keep/return to `{ requireMention:true }`
- Keep `channels.telegram.groupPolicy="allowlist"`

### C) Route reporters to Status Updates group only
- [ ] Point the canonical progress reporter (cron `ef5d92b1`) to the Status Updates group.
- [ ] Point the safety monitor (cron `f882cf04`) to the Status Updates group.
- [ ] Ensure no other cron/job posts to Ops groups.

### D) Validate behavior (acceptance)
- [ ] Progress ping posts only on delta and is silent.
- [ ] Safety monitor posts only on WARN/CRITICAL.
- [ ] No duplicates/timeouts for 24h.

## Decision points (need confirmation)
- Who should be in Status Updates: Kas only vs Kas+Jose.
- Whether Ops/Meeting Hall should be mention-required for Hermes (recommended: yes).

