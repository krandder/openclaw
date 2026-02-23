# Dependency Escalation Protocol

**Task:** T389
**Owner:** CEO Ops
**Last updated:** 2026-02-23

---

## Problem

Tasks get blocked and stay blocked. Of 22 currently blocked tasks, zero have a structured blocker description. Nobody knows what's needed, from whom, or by when. Blocked tasks silently rot in the backlog.

This protocol converts every blocked task into a structured ask with an owner, an SLA, and a kill date.

---

## Core Rule

**Every blocked task must have exactly one clear ask.**

Not "this is blocked because X." Instead: "I need [thing] from [person] by [date] so that [task] can proceed."

If a task is blocked and doesn't have this, it's not properly blocked — it's abandoned.

---

## 1. Blocker Classification

Every blocker falls into one of these categories:

| Type | Code | Example | Default SLA | Escalation |
|------|------|---------|-------------|------------|
| **Human decision** | `DECIDE` | "Need Kas to approve the API design" | 48h | CEO review at next WOR |
| **External dependency** | `EXTERNAL` | "Waiting for futarchy proposal to resolve on-chain" | 7d | Split or deprioritize at WOR |
| **Technical prerequisite** | `PREREQ` | "Needs T172 (CI green) before this can proceed" | Tracks parent task | Unblock parent first |
| **Information needed** | `INFO` | "Need SSH credentials for staging server" | 24h | Ask in next heartbeat |
| **Resource constraint** | `RESOURCE` | "Disk full, safe mode blocking execution" | 4h | Hermes auto-resolves or escalates |
| **Scope unclear** | `SCOPE` | "Requirements ambiguous, multiple approaches possible" | 48h | Analyst clarifies, then unblock |

---

## 2. Blocker Record Format

When marking a task as blocked, the blocker field **must** follow this format:

```
TYPE: [DECIDE|EXTERNAL|PREREQ|INFO|RESOURCE|SCOPE]
ASK: [One sentence: what exactly is needed]
FROM: [Person or role who can provide it]
IMPACT: [What's downstream — other tasks, deadlines, goals affected]
DUE: [Date by which this must be resolved, or task should be killed/deprioritized]
LOGGED: [ISO timestamp when blocker was filed]
```

### Example — good blocker record:

```
TYPE: EXTERNAL
ASK: Provide a Gnosis futarchy proposal address where CTF payoutDenominator > 0 (resolved proposal)
FROM: Kas or on-chain monitoring
IMPACT: T101 fork E2E tests cannot verify real CTF payout path; blocks full test coverage for FAO arbitration
DUE: 2026-03-01
LOGGED: 2026-02-14T18:58Z
```

### Example — bad (what we have today):

```
(no blocker field)
```

Or worse:

```
blocker=timebox_exceeded_40m
```

These tell you *what happened*, not *what's needed to fix it*.

---

## 3. How to File a Blocker

### For agents (automated)

Use the task_update script with structured blocker:

```bash
python3 scripts/task_update.py \
  --task-id <N> --status blocked \
  --blocker "TYPE: INFO | ASK: Need API key for LessWrong GraphQL access | FROM: Kas | IMPACT: T368 scraper cannot authenticate | DUE: 2026-02-25 | LOGGED: 2026-02-23T20:00Z"
```

### For the TASK_LOG

Append a structured entry:

```
2026-02-23T20:00:00Z | T368 | blocked | TYPE: INFO | ASK: Need LW API key | FROM: Kas | DUE: 2026-02-25 | status=blocked
```

### For the WOR (T387)

Blockers surface in the **Blockers + Dependencies** agenda item using the dependency ask format:

```
ASK: [What exactly is needed]
FROM: [Person or team]
WHY NOW: [What's blocked and downstream impact]
DUE: [Date]
```

---

## 4. SLA Enforcement

### Aging rules

| Blocker age | Action |
|-------------|--------|
| 0-24h | Normal. Blocker is fresh. Owner is expected to act. |
| 24h-48h | **Nudge.** If no progress, governor (hermes) pings the `FROM` person. |
| 48h-7d | **Escalate.** Blocker appears in next WOR as a top-3 item. CEO decides: push, split, or kill. |
| 7d-14d | **Split or kill.** Task must be either: (a) split into a part that can proceed without the dependency, or (b) deprioritized to backlog with a note. |
| > 14d | **Mandatory triage.** Task cannot remain blocked > 14d. Must be killed, backlogged, or have a new owner assigned to the dependency. |

### SLA by blocker type

| Type | SLA | What happens at SLA breach |
|------|-----|---------------------------|
| `DECIDE` | 48h | Escalate to CEO at next WOR; if CEO is the blocker, decision defaults to "proceed with best available option" |
| `EXTERNAL` | 7d | Split the task: extract what can proceed independently; park the external-dependent part |
| `PREREQ` | Tracks parent | If parent is also blocked, escalate both as a chain |
| `INFO` | 24h | Governor (hermes) pings the FROM person directly; if no response in 24h more, CEO decides |
| `RESOURCE` | 4h | Hermes auto-resolves (disk cleanup, service restart); if unresolvable, file 5WHY |
| `SCOPE` | 48h | Analyst files a clarification; if no response, proceed with stated assumptions and document them |

---

## 5. Escalation Ladder

```
            ┌─────────────────────────────────────┐
            │  Task gets blocked                   │
            │  Agent files structured blocker       │
            └──────────┬──────────────────────────┘
                       │
                       ▼
            ┌─────────────────────────────────────┐
            │  Level 0: Self-service (0-4h)       │
            │  - Agent tries to resolve itself     │
            │  - Checks if consulted agent can help│
            │  - RESOURCE blockers auto-resolved   │
            └──────────┬──────────────────────────┘
                       │ Unresolved after SLA
                       ▼
            ┌─────────────────────────────────────┐
            │  Level 1: Governor nudge (4h-48h)   │
            │  - Hermes pings the FROM person      │
            │  - Hermes checks if blocker is stale │
            │  - INFO/SCOPE blockers resolved here │
            └──────────┬──────────────────────────┘
                       │ Unresolved after SLA
                       ▼
            ┌─────────────────────────────────────┐
            │  Level 2: WOR escalation (48h-7d)   │
            │  - Appears in WOR top-3 blockers     │
            │  - CEO assigns owner + hard deadline  │
            │  - DECIDE blockers resolved here     │
            └──────────┬──────────────────────────┘
                       │ Unresolved after SLA
                       ▼
            ┌─────────────────────────────────────┐
            │  Level 3: Split or kill (7d-14d)    │
            │  - Task must be split or deprioritized│
            │  - EXTERNAL blockers handled here    │
            │  - No task stays blocked > 14d       │
            └─────────────────────────────────────┘
```

---

## 6. Blocker Dashboard View

The task dashboard should show blocked tasks with their structured ask. Recommended columns:

| Task | Type | Ask | From | Age | SLA status |
|------|------|-----|------|-----|------------|
| T101 | EXTERNAL | Resolved futarchy proposal address | Kas | 9d | OVERDUE |
| T172 | PREREQ | CI green (depends T171) | Coder | 5d | AT RISK |
| T323 | INFO | SSH CIDR ranges for hardening | Kas | 3d | OK |

**SLA status colors:**
- **OK** — within SLA
- **AT RISK** — > 50% of SLA elapsed
- **OVERDUE** — past SLA deadline

---

## 7. Retroactive Cleanup

The 22 currently blocked tasks need to be triaged. For each:

1. Determine if it's still relevant (some may be obsolete)
2. If relevant, file a structured blocker using the format in Section 2
3. If obsolete, move to `done` with note "obsolete — deprioritized" or `backlog`
4. If blocker is self-resolvable, unblock and set to `pending`

**Recommended triage command:**
```bash
python3 scripts/tasks.py --status blocked --json | \
  python3 -c "
import json, sys
tasks = json.load(sys.stdin)
for t in tasks:
    print(f'T{t[\"id\"]} [{t.get(\"priority\",\"?\")}] {t[\"title\"][:60]}')
    print(f'  ACTION NEEDED: File structured blocker or triage to backlog/done')
    print()
"
```

---

## 8. Integration Points

| System | How this protocol connects |
|--------|--------------------------|
| **task_update.py** | `--blocker` field must follow the structured format (Section 2) |
| **TASK_LOG.md** | Blocked entries use `TYPE: X \| ASK: Y \| FROM: Z \| DUE: D` format |
| **WOR (T387)** | Blockers + Dependencies agenda item pulls from this protocol |
| **Dashboard (T388)** | Blocked task view should parse and display structured blocker fields |
| **5WHY.md** | Recurring blocker patterns (same TYPE+FROM appearing 3+ times) trigger a 5WHY |
| **Heartbeat** | Governor checks for SLA breaches during routine heartbeat cycles |

---

## 9. Metrics (from T386 Scorecard)

Track these to measure whether the protocol is working:

| Metric | Target | Source |
|--------|--------|--------|
| Blocked tasks with structured blocker | 100% | tasks.json metadata.blocker field |
| Avg blocker age (days) | < 5d | Derived from LOGGED timestamp |
| Blocker resolution rate | > 70% per week | Blocked -> non-blocked transitions in TASK_LOG |
| Blockers resolved within SLA | > 80% | DUE vs actual resolution date |
| Repeat blocker signatures | 0 recurring | Same TYPE+FROM pattern in 3+ tasks |

---

## Quick Reference Card

```
FILING A BLOCKER:
  python3 scripts/task_update.py --task-id <N> --status blocked \
    --blocker "TYPE: [type] | ASK: [one sentence] | FROM: [who] | IMPACT: [what's affected] | DUE: [date] | LOGGED: [now]"

TYPES: DECIDE (48h) | EXTERNAL (7d) | PREREQ (tracks parent) | INFO (24h) | RESOURCE (4h) | SCOPE (48h)

AGING: 24h=nudge | 48h=WOR | 7d=split/kill | 14d=mandatory triage

RULE: One task, one ask, one owner, one deadline.
```
