# T746 — Cross-task journal context inheritance (non-child tasks)

## Problem

Parent→child context is naturally inherited through git branch ancestry. But many real workflows are **related, not hierarchical**:

- research task → implementation task
- dependency chains (`dependsOn` / `blockedBy`)
- repeated work in same subsystem/domain

Today, prompt building does not systematically include context from those related tasks.

---

## Recommendation (short)

Adopt a **hybrid model**:

1. **Automatic inheritance** for graph-native relations (dependencies and immediate prerequisite tasks).
2. **Explicit inheritance hints** for semantic relations that graph edges miss (same domain, follow-up task, manual carryover).
3. **Budgeted context packaging** with tiered payloads (summary first, detail only if budget allows).

This gives reliable defaults without removing operator control.

---

## Design decisions

## 1) Should prompt builder detect dependencies and load related journals?

**Yes.** Automatic loading should include:

- direct task dependencies (`task.dependencies` where `type="task"`)
- recently satisfied dependencies in this task’s history
- optional reverse relation (tasks that explicitly depended on this task) only when explicitly requested

This uses existing taskcore structure, so it is low-friction and deterministic.

## 2) Should there be explicit “context from” links?

**Yes, required.** Add task metadata field:

- `contextFrom: string[]` (task IDs like `"199"`, `"T199"` normalized internally)

Optional extension:

- `contextPolicy: "summary" | "detailed" | "auto"` (default `auto`)

Rationale: dependency edges are not enough for same-domain and sequential-but-unlinked work.

## 3) How much related journal context to include?

Use **tiered context units**, never raw full dump by default:

- **Tier A (always preferred):** task outcome summary (success/failure + key decisions + gotchas)
- **Tier B (if budget remains):** top N decision bullets + file paths + verification notes
- **Tier C (rare, budget surplus only):** focused excerpts from full journal

Default behavior: include Tier A from multiple related tasks before Tier B/C from any single task.

## 4) Automatic vs explicit?

**Hybrid policy:**

- Automatic for structural relations (dependencies)
- Explicit for semantic relations (`contextFrom`)
- Explicit links override ranking order

## 5) Context budget handling

Introduce a dedicated prompt-builder envelope:

- Reserve max **25% of prompt tokens** for inherited cross-task context.
- Hard cap: e.g. `MAX_INHERITED_CONTEXT_TOKENS=1200` (configurable).
- Candidate packing order:
  1. explicit `contextFrom`
  2. direct dependencies
  3. same-domain recent tasks (optional, low priority)

Stop adding candidates when budget is exhausted.

---

## Prompt builder algorithm (proposed)

## Inputs

- Current task `T`
- Task graph/state from core
- Journal index (task summary artifacts)
- Optional metadata: `contextFrom`, `domain`, `tags`

## Candidate discovery

Build ordered candidate set:

1. `explicitCandidates` = `T.metadata.contextFrom`
2. `dependencyCandidates` = task dependencies (`type=task`, preferably fulfilled/completed)
3. `domainCandidates` (optional phase-2) = recent done/review tasks with matching `metadata.domain`

Deduplicate by task id.

## Candidate scoring

Score each candidate:

- +100 explicit link
- +70 direct dependency
- +40 same domain/tag overlap
- +30 terminal status is done/review-ready with evidence
- -30 stale/old beyond recency window

Sort descending, then package by budget.

## Packaging strategy

For each candidate in order:

1. Try Tier A summary (small)
2. If remaining budget > threshold, add Tier B
3. Tier C only for top 1–2 candidates and only if still under cap

If no journal exists, include one-line pointer: `T199 referenced but no journal summary available`.

---

## Data contract for journal summaries

Prompt builder should consume normalized summary records (generated at task review/done):

```json
{
  "taskId": "199",
  "title": "Research X",
  "status": "done",
  "summary": "Validated approach A over B due to...",
  "decisions": ["Use API v2", "Reject polling fallback"],
  "gotchas": ["Endpoint caps at 100 rows"],
  "files": ["docs/x.md", "core/y.ts"],
  "verification": ["unit tests abc", "manual check xyz"],
  "updatedAt": 1730000000000
}
```

Key point: prompt builder reads compact summaries, not full journals by default.

---

## Prompt output shape (example)

Add a dedicated section before task instructions:

```md
## Related Task Context (Inherited)

### T199 — Research X (dependency)
- Outcome: Approach A selected.
- Key decisions:
  - Use API v2 endpoint `/foo`.
  - Avoid legacy parser.
- Gotchas:
  - API returns max 100 rows unless cursor provided.

### T188 — Domain precedent (explicit contextFrom)
- Outcome: Prior implementation failed due to timeout in worker pool.
- Reuse note: keep batch size <= 20.
```

This keeps context auditable and skimmable.

---

## Automatic safety rules

- Never include unrelated raw logs by default.
- Never exceed inherited-context budget cap.
- Prefer completed/verified tasks over active/unresolved ones.
- If conflicting prior context exists, include conflict marker instead of silently picking one.

---

## Rollout plan

## Phase 1 (low risk, immediate)

- Add `contextFrom` metadata support
- Add dependency-based automatic inheritance
- Add Tier A summary inclusion with fixed cap

## Phase 2

- Add scoring/ranking + Tier B expansion
- Add same-domain candidate discovery (`metadata.domain`)

## Phase 3

- Add diagnostics in prompt builder logs:
  - candidates found
  - included/skipped and why
  - token usage by inherited context

---

## Why this approach

- Uses existing taskcore dependency model where reliable
- Provides explicit control for non-graph relationships
- Prevents token blowups with predictable budget caps
- Keeps inherited context concise, auditable, and relevant

In short: **automatic where deterministic, explicit where semantic, always budgeted**.