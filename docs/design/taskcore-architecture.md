# Taskcore Architecture

## Overview

Taskcore is a task orchestration system with a pure-functional core state machine
and a middle layer that handles I/O (HTTP, agent dispatch, notifications, persistence).

- **Repo**: `futarchy-fi/taskcore` (public, MIT)
- **Local path**: `/home/ubuntu/.openclaw/workspace/core/`
- **Daemon**: systemd `taskcore-daemon.service`, HTTP on `127.0.0.1:18800`
- **As of 2026-03-04**: 754 tasks, 97 tests, 4 PRs landed in one session

## Directory Structure

```
core/
  core/           Pure state machine (types, reducer, validator, clock, invariants)
  core/test/      97 tests (reducer, validator, invariants, scenarios, JSONL persistence)
  middle/         I/O layer (daemon, HTTP, dispatcher, prompt, journal, worktree)
  middle/test/    HTTP API tests
  scripts/        Migration tools (SQLite → JSONL)
```

## Persistence Backends

- **JSONL** (default): append-only event log with fsync, in-memory cache, snapshot support
  - Config: `TASKCORE_BACKEND=jsonl`, `TASKCORE_EVENT_LOG_DIR`
  - Files: `core/jsonl-persistence.ts`, 525 lines of tests
  - Corruption recovery: skips invalid events, renumbers sequences
- **SQLite**: original backend, still supported
  - Config: `TASKCORE_BACKEND=sqlite`, `ORCHESTRATOR_DB`
- **Migration**: `scripts/migrate-to-jsonl.ts` converts SQLite → JSONL

## Core Event Types (as of 2026-03-04)

### Lifecycle
- TaskCreated, TaskCompleted, TaskFailed, TaskCanceled, TaskBlocked
- **TaskExhausted** — budget exhaustion pauses (not kills) tasks
- **TaskRevived** — brings terminal failed/blocked tasks back to life

### Agent dispatch
- LeaseGranted, LeaseExpired, AgentStarted, AgentExited

### Phases
- PhaseTransition, RetryScheduled, BackoffExpired

### Decomposition
- DecompositionCreated, ChildCostRecovered

### Review
- ReviewVerdictSubmitted, ReviewPolicyMet

### Structural (bypass terminal check)
- **TaskReparented** — move tasks between parents (cycle detection, stale guards)
- **MetadataUpdated** — live metadata patching (priority validation)
- **BudgetIncreased** — increase cost/attempt budgets

### Other
- WaitRequested, WaitResolved, DependencySatisfied
- CheckpointTriggered, CheckpointCreated, StateReverted

## Journal & Worktree System (2026-03-04)

### Journal Repo (`~/.openclaw/journal`)
- Bare git repo, one branch per task: `task/T{id}`
- Each branch has `tasks/T{id}/journal.md` and optionally `failure-summary.md`
- Branches are created from parent task branch (or main)
- Merged into parent/main on task completion
- Unmerged branches = failure archive (sibling failures visible to retries)

### Worktrees (`/tmp/taskcore-worktrees/`)
- Created per dispatch: `journal-T{id}` and optionally `code-T{id}`
- Journal worktree: agent writes observations to `JOURNAL_PATH` env var
- Code worktree: agent makes changes in `CODE_WORKTREE` env var (if `metadata["repo"]` set)
- Cleaned up on agent exit (branches preserved)
- git-crypt symlinks propagated from main repo to worktrees
- Stale worktrees cleaned on daemon startup

### Dispatcher Flow
1. `createTaskBranch()` — ensure journal branch exists
2. `createWorktree()` — journal + optional code worktrees
3. Spawn agent with `JOURNAL_PATH`, `CODE_WORKTREE` env vars
4. On success: `commitJournal()`, remove worktrees
5. On failure: `discardUncommitted()`, `writeFailureSummary()`, remove worktrees
6. On task completion: `mergeTaskBranch()` into parent/main

### Prompt Injection
- Parent context: parent task's journal.md (truncated to 3000 chars)
- Sibling failures: failure-summary.md from unmerged branches (up to 5)
- Workspace paths: journal + code worktree locations
- Review prompts: include journal content + code diff from worktree branch

## Registry (`middle/registry.ts`)
- Loads agent/member definitions from `agents/registry.json`
- Validates assignee/reviewer/consulted roles
- Dispatcher skips human-assigned tasks (won't auto-dispatch to kelvin/arthur)

## Dashboard API Sidecar (`middle/dashboard-api.ts`)
- Separate HTTP server on port 18801
- Exposes: sessions, incidents, models, comms/directory, user prefs
- Reads from incidents.db, session JSONL files, telegram directory

## Key Patterns & Lessons

### Splitting PRs from a single working tree
- Save all changes with `git stash --include-untracked`
- Extract per-file patches: `git diff stash@{0}^..stash@{0} -- <file>`
- Extract untracked files: `git show stash@{0}^3:<file>`
- For shared files (types.ts, config.ts), apply hunks selectively via Edit tool
- Each PR branch starts from main, applies only its feature's changes

### Post-merge compilation issues
- When PR A adds validator stubs and PR B adds early returns for the same events,
  the stubs become unreachable after both merge. TypeScript's exhaustive switch
  check catches this. Fix: remove the unreachable stubs.
- When a file imports a module added in another PR, both PRs need the module or
  main breaks between merges. Include shared dependencies in all PRs.

### Worktree + git-crypt
- Worktrees don't inherit git-crypt keys. Must symlink `.git/git-crypt` from
  main repo into worktree's git dir. The worktree's `.git` is a file containing
  `gitdir: <path>` — resolve that to find the actual git dir.

### Non-fatal everything in dispatch
- Journal/worktree operations are wrapped in try/catch. If git fails, dispatch
  continues without isolation. This prevents infrastructure issues from blocking
  the task pipeline.
