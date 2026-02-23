# T387 — Weekly Operating Review (WOR) Template + Agenda

Date: 2026-02-18 (UTC)
Owner: CEO Ops lane

## Purpose
Run a deterministic weekly review that converts evidence into decisions, not status noise.

## Inputs (required)
- `.taskmaster/tasks/tasks.json` (current state)
- `TASK_LOG.md` (last 7 days)
- `5WHY.md` (open/new incidents)
- `docs/t386-ceo-ops-scorecard-inventory.md` (KPI definitions)

## Weekly WOR Agenda (45 minutes, UTC)
1. **Throughput check (10 min)**
   - Tasks done this week by priority
   - In-progress age outliers
2. **Reliability check (10 min)**
   - Cron failures/timeouts/regressions
   - Any safe-mode activations
3. **Blockers + dependencies (10 min)**
   - Top 3 blocked tasks by impact
   - One clear external dependency ask per blocker
4. **Incidents + controls (10 min)**
   - New/recurring signatures in 5WHY
   - Control added this week (prevention/detection/recovery)
5. **Decisions + next 7 days (5 min)**
   - Approve top priorities and owners
   - Record decision log entries

## Deterministic Review Checklist
- [ ] Extract weekly KPI snapshot (throughput, blocked pressure, reliability)
- [ ] List top 3 wins with evidence (task ids/log lines)
- [ ] List top 3 active risks with owner + next action date
- [ ] List dependency asks (single clear ask, owner, due date)
- [ ] Record decisions taken and revisit date
- [ ] Publish 7-day priority sequence

## Weekly Output Template (copy/paste)
**Week of:** YYYY-MM-DD

**Top wins (max 3)**
- [T###] … (evidence: …)

**KPI snapshot**
- Throughput: …
- Blocked pressure: …
- Reliability: …

**Active risks (max 3)**
- Risk: … | Owner: … | Next action by: …

**Dependencies / asks (max 3)**
- Ask: … | Needed from: … | Why now: … | Due: …

**Decisions logged**
- Decision: … | Owner: … | Revisit: …

**Next 7-day priorities**
1. …
2. …
3. …

## Evidence
This artifact standardizes a repeatable weekly operating review and directly uses T386 scorecard inputs.
