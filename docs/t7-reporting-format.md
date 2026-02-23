# T7 Inbox Monitor Reporting Format + Cadence

## Cadence
- Run cadence: every 30 minutes during active hours (08:00-22:00 UTC).
- Quiet hours (22:00-08:00 UTC): run every 2 hours.
- Immediate run triggers:
  - New unresponded DM from priority contacts.
  - Unresponded DM age crosses 4h or 24h threshold.
  - Candidate group thread score changes from below to above threshold.

## Report structure (send only when there is delta)
1. **Pending reply list**
   - chat_id / username
   - wait time (minutes/hours)
   - last incoming snippet
   - why it matters (priority reason)
   - suggested next action (one-line draft direction)

2. **Candidate group threads**
   - group/chat id
   - relevance score
   - reason flagged (mentions, keywords, recency)
   - suggested action (read now / defer / mute)

3. **Summary line**
   - `pending_dm_count`, `overdue_count`, `candidate_group_count`
   - top priority item

## Severity levels
- **P1**: VIP/urgent DM waiting >30 min.
- **P2**: Any DM waiting >4h or containing direct ask.
- **P3**: Informational group thread candidate.

## Output examples
- `P1 DM pending: @partner_name waiting 52m | asks for approval on deploy rollback | next: send go/no-go now.`
- `Group candidate: -100123... score=0.87 | keyword match 'incident' + 7 unread | next: review thread before next standup.`

## Delivery rule
- Suppress no-op updates; emit only on measurable change (new item, severity change, resolved item, blocker).
