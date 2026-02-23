# Weekly Operating Review (WOR) — Runbook

**Owner:** CEO
**Cadence:** Weekly, same day/time each week (recommended Monday UTC)
**Duration:** 45 minutes
**Last updated:** 2026-02-23

---

## Purpose

Convert a week of execution evidence into three things: validated wins, named risks with owners, and a prioritized 7-day plan. No status theater — every agenda item requires evidence or gets skipped.

---

## Pre-Meeting Data Collection (10 min before, or automated)

Run these commands to generate the raw inputs. All outputs go to `docs/ops/wor/YYYY-MM-DD/`.

```bash
# Create output directory
WOR_DATE=$(date -u +%Y-%m-%d)
mkdir -p docs/ops/wor/$WOR_DATE

# 1. THROUGHPUT — tasks completed this week by priority
python3 scripts/tasks.py --status done --json | \
  python3 -c "
import json, sys
from datetime import datetime, timedelta
cutoff = (datetime.utcnow() - timedelta(days=7)).isoformat()
tasks = json.load(sys.stdin)
week = [t for t in tasks if t.get('completedAt','') >= cutoff]
by_pri = {}
for t in week:
    p = t.get('priority','medium')
    by_pri.setdefault(p, []).append(t)
print(f'Tasks done this week: {len(week)}')
for pri in ['critical','high','medium','low']:
    items = by_pri.get(pri, [])
    print(f'  {pri}: {len(items)}')
    for t in items[:5]:
        print(f'    T{t[\"id\"]} — {t[\"title\"][:60]}')
" > docs/ops/wor/$WOR_DATE/throughput.txt

# 2. BLOCKED PRESSURE — currently blocked tasks
python3 scripts/tasks.py --status blocked --json > docs/ops/wor/$WOR_DATE/blocked.json

# 3. IN-PROGRESS AGE — tasks that might be stale
python3 scripts/tasks.py --status in-progress --json > docs/ops/wor/$WOR_DATE/in-progress.json

# 4. INCIDENTS — open/mitigated incidents from 5WHY
grep -E "^## Incident|^State:|^Status:" team/5WHY.md > docs/ops/wor/$WOR_DATE/incidents.txt 2>/dev/null

# 5. PENDING QUEUE — what's waiting, by priority
python3 scripts/tasks.py --status pending --json > docs/ops/wor/$WOR_DATE/pending.json
```

### If automation isn't available

Manually extract from these files:
- `.taskmaster/tasks/tasks.json` — all task state
- `team/TASK_LOG.md` — last 7 days of entries (grep for this week's dates)
- `team/5WHY.md` — open/mitigated incidents
- `data/task-dashboard/state.json` — dashboard freshness metadata

---

## Agenda

### 1. Delivery Check (10 min)

**Question:** Are we shipping at the right pace on the right things?

| Check | How to assess | Evidence source |
|-------|--------------|-----------------|
| Tasks done this week | Count by priority tier | `throughput.txt` |
| High-priority completion rate | (done high+critical) / (total high+critical attempted) | `tasks.py --status done --priority high` |
| In-progress age outliers | Any task in-progress > 48h? | `in-progress.json` — check `startedAt` |
| Stale reviews | Any task in review > 24h? | `tasks.py --status review` |

**Decision gates:**
- If throughput < previous week by >30%, name the cause (blocked? deprioritized? scope creep?)
- If any task is in-progress > 72h without a blocker logged, either split it or mark it blocked with a question

**Output:**
```
Done this week: N (critical: _, high: _, medium: _, low: _)
Done last week: N (for comparison — pull from prior WOR)
In-progress age outliers: T###(Xh), T###(Xh)
Stale reviews: T###(Xh)
```

---

### 2. Reliability Check (10 min)

**Question:** Is the system healthy enough to trust unattended execution?

| Check | How to assess | Evidence source |
|-------|--------------|-----------------|
| Cron job health | Any job with consecutiveErrors > 0? | `openclaw cron list` or `data/task-dashboard/state.json` |
| Safe-mode activations | Any safe_mode_critical events this week? | `team/TASK_LOG.md` — grep `safe_mode` |
| Worker execution rate | Completions per hour in last 24h | `team/memory/claw-review-memory.md` |
| Dashboard freshness | Is `state.json` generatedAt < 15 min old? | `data/task-dashboard/state.json` `_meta.generatedAt` |
| Gateway uptime | Any restarts this week? | `systemctl status openclaw-gateway` |

**Decision gates:**
- If any cron job has consecutiveErrors >= 3, escalate immediately (don't wait for end of meeting)
- If safe-mode activated > 2x this week, file a 5WHY incident

**Output:**
```
Cron health: OK / DEGRADED (list failing jobs)
Safe-mode events: N this week (causes: ...)
Worker throughput: ~N completions/hour
Dashboard: FRESH / STALE (age: Xm)
Gateway: UP since YYYY-MM-DD / RESTARTED N times
```

---

### 3. Blockers + Dependencies (10 min)

**Question:** What's stuck, and what's the single clearest ask to unstick it?

Pull from `blocked.json`. For each blocked task:

| Field | Required |
|-------|----------|
| Task ID + title | Yes |
| Blocker description | Yes (from `blocker` field) |
| Days blocked | Yes (from `blockedAt` or last status change) |
| Impact | What's downstream? Other tasks depending on this? |
| One clear ask | Who needs to do what by when to unblock? |

**Rules:**
- Maximum 3 blockers discussed (highest impact first)
- Each blocker must leave the meeting with: **owner**, **single ask**, **due date**
- If a task has been blocked > 7 days with no progress, decide: split it, deprioritize it, or kill it

**Dependency ask format (one per blocker):**
```
ASK: [What exactly is needed]
FROM: [Person or team]
WHY NOW: [What's blocked and downstream impact]
DUE: [Date — must be specific]
```

**Output:**
```
Blocked tasks: N total
Top 3 by impact:
1. T### — [title] | blocked Xd | Ask: [ask] from [who] by [date]
2. T### — [title] | blocked Xd | Ask: [ask] from [who] by [date]
3. T### — [title] | blocked Xd | Ask: [ask] from [who] by [date]
```

---

### 4. Incidents + Controls (10 min)

**Question:** Did we get surprised? Did we learn from it?

Review `team/5WHY.md` for:

| Check | Details |
|-------|---------|
| New incidents this week | Any `## Incident 20XX-...` entries with dates in the last 7 days |
| Open incidents (not yet verified) | State != `verified` or `closed` |
| Recurring signatures | Same root cause pattern appearing in multiple incidents |
| Controls shipped this week | Grep TASK_LOG for `control` or `prevention`/`detection`/`recovery` keywords |

**For each open incident:**
```
Incident: [ID]
State: open / mitigated / verified
Root cause: [1-line summary]
Controls added: prevention=[Y/N] detection=[Y/N] recovery=[Y/N]
Next action: [What + who + by when]
```

**Decision gates:**
- Any incident open > 14 days without a prevention control → escalate
- Any recurring signature (same root cause in 2+ incidents) → file a new systemic incident

**Output:**
```
New incidents: N
Open incidents: N (list IDs)
Recurring signatures: [pattern] (incidents: #, #)
Controls shipped: N (prevention: _, detection: _, recovery: _)
```

---

### 5. Decisions + Next 7 Days (5 min)

**Question:** What are we committing to this week, and who owns what?

**Priority sequence** — rank the top tasks for next week. Pull from `pending.json`, filtered by priority.

```
NEXT 7-DAY PRIORITIES (ordered):
1. T### — [title] | assignee: [who] | why first: [reason]
2. T### — [title] | assignee: [who] | why first: [reason]
3. T### — [title] | assignee: [who] | why first: [reason]
4-N. [remaining in priority order]
```

**Decision log** — any decisions made during this WOR:
```
DECISION: [What was decided]
OWNER: [Who executes]
REVISIT: [Date to check if decision is still right]
CONTEXT: [Why this decision was made — 1 sentence]
```

**Rules:**
- No more than 5 high-priority items active simultaneously
- Every decision gets a revisit date (default: next WOR)
- If backlog > 30 pending tasks, spend 5 min triaging: kill, deprioritize, or split

---

## Post-Meeting Actions (within 1 hour)

1. **Publish the WOR output** to `docs/ops/wor/YYYY-MM-DD/summary.md` using the template below
2. **Update task states** for any decisions made (reprioritize, reassign, kill)
3. **File dependency asks** as structured blocker entries on the relevant tasks
4. **Send the summary** to stakeholders (Telegram or wherever the team communicates)

---

## WOR Output Template

Copy this to `docs/ops/wor/YYYY-MM-DD/summary.md` and fill in:

```markdown
# Weekly Operating Review — YYYY-MM-DD

## Top Wins (max 3)
- [T###] [title] — evidence: [what shipped/passed/resolved]
- [T###] [title] — evidence: [...]
- [T###] [title] — evidence: [...]

## KPI Snapshot
| Metric | This week | Last week | Trend |
|--------|-----------|-----------|-------|
| Tasks done | N | N | +/- |
| High-priority done | N | N | +/- |
| Blocked count | N | N | +/- |
| Avg blocked age (days) | N | N | +/- |
| Incidents opened | N | N | +/- |
| Incidents closed/verified | N | N | +/- |
| Cron failures | N | N | +/- |
| Safe-mode activations | N | N | +/- |

## Active Risks (max 3)
| Risk | Owner | Next action | Due |
|------|-------|-------------|-----|
| [description] | [who] | [action] | [date] |

## Dependency Asks (max 3)
| Ask | From | Why now | Due |
|-----|------|---------|-----|
| [what] | [who] | [impact] | [date] |

## Decisions
| Decision | Owner | Revisit | Context |
|----------|-------|---------|---------|
| [what] | [who] | [date] | [why] |

## Next 7-Day Priorities
1. T### — [title] | [assignee]
2. T### — [title] | [assignee]
3. T### — [title] | [assignee]

## Notes
[Anything else worth recording]
```

---

## Cadence Rules

1. **Never skip the WOR.** If the CEO can't attend, delegate to the next person and publish the output anyway.
2. **45 minutes max.** If you can't fit it in 45 minutes, your backlog is too large — triage first.
3. **Evidence or skip.** Don't discuss items without evidence. "I think X is stuck" is not evidence. "T### has been in-progress for 96h with no TASK_LOG entry since Tuesday" is evidence.
4. **One ask per blocker.** Compound asks don't get resolved. Break them down.
5. **Decisions are logged immediately.** Not "after the meeting." During.
6. **Week-over-week comparison is mandatory.** Trends matter more than snapshots.
