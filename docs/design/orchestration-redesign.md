# Orchestration Redesign — Project Memory

## What This Is

Kelvin and Claude designed a complete rebuild of the task orchestration system from first principles. The old system (task-executor.mjs, ~1000 lines of JS) suffered from infinite review/work loops, session bloat, no task isolation, and agents self-modifying the control plane. The new system is event-sourced, formally verifiable, and structured as a reference monitor.

## Key Documents

- `docs/ops/orchestration-redesign/00-brainstorm-state.md` — All design decisions and Kelvin's preferences
- `docs/ops/orchestration-redesign/01-core-spec.md` — Complete core specification (the primary reference)
- `docs/ops/orchestration-redesign/02-codex-round2-instructions.md` — Bug fixes and test additions for Codex
- `docs/ops/orchestration-redesign/deep-research-prompt.md` — Academic research prompt used for foundations

## Implementation

- Location: `/home/ubuntu/.openclaw/workspace/core/` (standalone git repo)
- Language: TypeScript, JSONL persistence (default) or SQLite (legacy)
- Structure: `core/{types,validator,reducer,invariants,persistence,scheduler,clock,index}.ts` + `core/jsonl-persistence.ts`
- Tests: `core/test/{reducer,validator,invariants,scenarios,property}.test.ts` (97+ tests)
- Specs (stubs): `core/spec/{task-lifecycle.tla, task-structure.als}`
- Initial implementation by Codex passed 8/8 tests + typecheck
- Round 2: complete. System is LIVE with 757+ tasks as of 2026-03-04.

## Architecture: Three Layers

### Core (verified, TLA+ specified, Kelvin reviews every change)
- Event-sourced state machine (append-only log + pure reducer)
- Reference monitor: agents cannot mutate control plane state, only propose events
- State = (Phase, Condition) tuple for non-terminal tasks
- Phases: analysis, decomposition, execution, review
- Conditions: ready, leased, active, waiting, retryWait
- Terminal states: done, failed, blocked, canceled (absorbing — no reopen)
- Fencing tokens prevent stale agent results
- Two budget systems: attempt budgets (per-task, per-phase) + cost budgets (per-tree, conserved)
- Failure summaries required for failed/blocked transitions
- Checkpoints + revert semantics (world state reverts, search state never reverts)
- Session policy enforcement (fresh vs continuable per phase)
- Context isolation enforcement
- 25+ event types (including TaskExhausted, TaskRevived, MetadataUpdated, BudgetIncreased, TaskReparented), validated by reducer before append

### Middle (structured, testable, evolves over time)
- Context management: template selection, slot filling, budget numbers, summarization
- Scheduling intelligence: priority, agent-task matching, concurrency
- Review policy orchestration: Delphi, debate, multi-reviewer
- Worktree lifecycle: git branch/checkout/tag operations
- Failure analysis: digest consolidation, approach novelty checking
- Future: actor-critics, bandits, prompt evolution, prediction markets

### Periphery (agent-modifiable via PRs, lowest scrutiny)
- Prompt templates, agent memory, decomposition strategies, model configs

## Key Design Decisions

1. **Event sourcing** — state derived from append-only log, crash recovery = replay
2. **Terminal absorption** — done/failed/blocked/canceled never transition out; create successor tasks
3. **Phase transitions always reset to ready** — new agent needs leasing
4. **execution → analysis (not directly to blocked)** — friction before giving up
5. **Tree structure** for task hierarchy (not DAG)
6. **AND completion** with parent integration review after children complete
7. **Versioned decompositions** — re-decompose creates new version, old children canceled
8. **Decomposition checkpoints** — specific children trigger parent re-analysis on completion
9. **Cost conservation law** — sum(consumed + remaining) across tree = root budget; minimum cost = 1
10. **Cost recovery** — unused child budget returns to parent for reallocation
11. **Review cycles through conditions per reviewer** — review.ready → leased → active per reviewer
12. **RACI model** — dependencies with type/timing/blocking flags
13. **Three kinds of state** — hard (revertable via git), soft (logged only), search (never reverted)
14. **Search framing** — task execution = search through solution space with backtracking
15. **Analyzer agent** — strategic decisions (decompose? execute? different approach?) are periphery; core enforces rules
16. **Context budget values set by middle, enforcement by core**
17. **Formal verification** — TLA+ for temporal properties, Alloy for structural invariants

## Root Cause of Old System Failures

- Orchestrator session bloated to 16MB (2177 lines), causing context overflow crashes
- Review phase had 82% failure rate (agent crashes)
- Tasks exit successfully → revert to pending → re-dispatch immediately = infinite loop
- Multiple writers to tasks.json (executor, MCP tool, delegate.py) with no coordination
- No session isolation between task runs
- Control plane mutable by agents (same workspace)

## Kelvin's Values (Critical)

- Correctness over speed
- Understanding over convenience
- Small owned code over large dependencies
- Reviews specs (TLA+) more than implementations
- Wants formal verification heavily leveraged
- OK with complex core, not OK with gigantic mess
- Agents self-improve periphery via PRs he reviews
- Core changes also via PRs with his approval
- Never add Co-Authored-By lines in commits
- System is now LIVE (757+ tasks as of 2026-03-04) — old pause was for initial stabilization only
- Thinks of the system as search over solution space
- Wants to handle genuinely hard problems, not just big ones
- Patient, willing to move slowly to get it right
