# Telegram — Status Updates group (proposal + checklist)

Goal: create a dedicated, low-noise Telegram group where Hermes posts routine progress updates and where Kas can optionally drop lightweight commands. Keep main DMs/other groups clean.

## 1) Create the group
1. In Telegram, create a new group.
2. Name suggestion: **Hermes — Status Updates**.
3. Add participants:
   - Kas
   - @azhermes_bot
   - (optional) Jose / other stakeholders who should *read* updates
4. Pin this group in Telegram so it’s easy to find.

## 2) Permissions & hygiene
Recommended group settings:
- Disable “send media” for everyone except admins (optional).
- Restrict who can post if you want it *read-only*:
  - Option A (recommended): only admins can post; keep it read-only.
  - Option B: allow posting but agree that only status/ops go here.

## 3) Capture the chat_id (required for allowlist)
We need the numeric `chat_id` for OpenClaw’s Telegram allowlist.

Fast ways:
- Add **@RawDataBot** to the group, send any message, and copy the `chat_id` it reports.
- Or add **@getidsbot**, run `/start` and follow prompts.
- Or forward a message from this group to Kas’s DM with a bot that includes ids.

Record:
- Group name:
- `chat_id`:

## 4) Decide mention policy (requireMention)
Choose how Hermes should treat incoming messages in this group:
- **requireMention=false**: Hermes can process any message (useful for quick commands; higher risk of loops/noise).
- **requireMention=true**: Hermes only reacts when explicitly mentioned (safer / quieter).

Recommendation for a status-updates group:
- If the group is read-only: **requireMention=false is fine** (since only admins post).
- If anyone can chat: set **requireMention=true** to avoid accidental triggers.

## 5) OpenClaw config changes (what will be updated)
Once `chat_id` is known, update OpenClaw:
- Add this group’s `chat_id` to Telegram allowlist.
- Set `requireMention` for this group according to the decision above.
- Ensure progress ping cron targets this group (and stays silent/delta-only).

## 6) Migration plan
1. Keep existing update destinations running for 24h in **delta-only** mode.
2. Start sending routine progress updates to the new group.
3. After 24h with no regressions/noise, remove old destinations.

## 7) Smoke test checklist
After config update:
- Send a test message in the group.
- Confirm Hermes can post a message to the group.
- Confirm routine progress ping posts **only when there’s a delta**.
- Confirm no duplicate posts.
- Confirm no cross-bot loops.

## Notes
- If the bot is on webhook, it can’t reliably discover new chat_ids via `getUpdates` (409 conflict), so we *must* capture the `chat_id` via one of the methods above.
