# T28 Scope v1 — Telegram Personal Inbox Intelligence

Date: 2026-02-20 UTC
Task: T28

## Objective
Define a deterministic v1 scope for Telegram inbox intelligence across DMs + groups (WhatsApp-like operator experience) with measurable acceptance checks.

## v1 capability slices
1. **Unified conversation feed**
   - Merge DM + group threads into a single sortable inbox view.
2. **Priority ranking**
   - Score items by recency, mentions, unread count, and sender importance.
3. **Digest generation**
   - Produce concise actionable summaries (who/what/when/needed action).
4. **Follow-up state tracking**
   - Mark thread status: open / waiting / done.
5. **Noise controls**
   - Mute low-value threads and enforce anti-loop reply constraints.

## Deterministic acceptance checks
- Feed includes both DM and group messages in one ordered list.
- Ranking output is reproducible for same input snapshot.
- Digest output includes at least: actor, issue, requested action, urgency.
- Follow-up status persists and is queryable in state export.
- Noise controls reduce low-priority thread resurfacing in next cycle.

## Non-goals (v1)
- Autonomous replying to users without human approval.
- Cross-platform ingestion beyond Telegram.
- ML retraining loop inside worker lane.

## Next implementation plan (ordered)
1. Define normalized message schema and thread-id rules.
2. Add deterministic ranking function with explicit weights.
3. Add digest formatter + evidence artifact output.
4. Add follow-up state storage and UI/state export surfaces.
5. Add no-reply/anti-loop safeguards in action layer.
