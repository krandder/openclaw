# T745 — Claude Code auto-memory per-agent segregation plan

## TL;DR decision

Adopt **Approach D (hybrid)**:

1. **Per-agent view directories** to isolate Claude project identity by cwd path.
2. **Git sync pipeline** to persist/review memory in-repo under `agents/{type}/claude-memory/`.

Use a **light bidirectional strategy**:
- **Bootstrap import** (`repo -> Claude`) only when Claude memory for that agent is missing/empty.
- **Primary export** (`Claude -> repo`) on agent shutdown + periodic cron snapshot.

This avoids runtime fragility while giving segregation, version control, and recovery.

---

## Current state observed

- Shared Claude memory exists at:
  - `~/.claude/projects/-home-ubuntu--openclaw-workspace/memory`
- It currently contains **16 files (~148KB)**.
- Project folders in `~/.claude/projects/` are path-derived, e.g.:
  - `-home-ubuntu--openclaw-workspace`
  - `-home-ubuntu--openclaw-workspace-coder`
  - `-home-ubuntu--openclaw-workspace-analyst`

This confirms Claude maintains memory per project path key, and today multiple agents can still converge into the same project path depending on launch cwd.

---

## Evaluation of options

## A) Per-agent view directories

**Pros**
- Native segregation by path (least invasive to Claude internals).
- Easy mental model: each agent launches from a stable, unique cwd.
- No patching of Claude-managed files.

**Cons / risks**
- Symlink/canonical path behavior can collapse identities if resolved to same physical path.
- Requires launch discipline (every agent must start in its designated view path).

**Verdict**: good foundation, but insufficient alone for git traceability.

## B) Symlink Claude `memory/` into repo

**Pros**
- Directly solves git tracking.

**Cons / risks**
- Coupled to Claude internal directory layout under `~/.claude/projects/...`.
- Potential breakage on Claude upgrades if layout/permissions change.
- Harder rollback if symlink target gets invalid.

**Verdict**: avoid as primary architecture; keep as emergency/manual tactic only.

## C) Cron snapshot sync only

**Pros**
- Non-invasive and resilient.
- Works even if Claude internals change.

**Cons**
- Does not enforce segregation by itself.
- Possible lag between runtime changes and repo state.

**Verdict**: required for traceability, but needs A for clean separation.

## D) Hybrid (A + C)

**Pros**
- Segregation + git history + recovery path.
- Minimal dependence on undocumented Claude internals.

**Cons**
- Slightly more moving pieces (launcher contract + sync job).

**Verdict**: **chosen**.

---

## Answers to required questions

### 1) How does Claude resolve project path (literal cwd vs canonicalized)?

Practical evidence indicates project keys are derived from the launch path string (path-derived directory names in `~/.claude/projects/`).

However, Claude shell execution uses canonical cwd updates (`pwd -P` semantics in CLI runtime), so **symlink-only identity is not guaranteed stable across long sessions**.

**Design implication**: prefer real, distinct per-agent directories (or bind mounts) over pure symlink aliases when possible.

### 2) Does symlinking workspace break anything?

Usually not for basic file access, but risks include:
- identity collapse due to canonicalization,
- confusing relative paths in logs/tools,
- permission edge cases in mixed-user setups.

So symlink views are acceptable only if tested; real directories/bind mounts are safer.

### 3) Migration path from shared -> per-agent without losing memory

1. Freeze and snapshot current shared memory folder.
2. Create per-agent repo targets:
   - `agents/coder/claude-memory/`
   - `agents/analyst/claude-memory/`
   - `agents/ceo/claude-memory/`
   - etc.
3. Seed each with:
   - shared baseline (`cp -a`), then
   - optional agent-specific pruning.
4. Configure each agent to launch from unique cwd view.
5. First run: verify each agent writes to distinct Claude project dir.
6. Enable export sync to keep repo updated.
7. After stable period, deprecate old shared folder.

### 4) Should sync be bidirectional?

**Yes, but asymmetric**:
- Default source of truth during runtime: Claude memory.
- Repo is durable audited snapshot.
- On startup, import from repo only when Claude memory is missing/empty (or explicit restore mode).

This prevents accidental rollback from stale repo commits while preserving disaster recovery.

---

## Implementation steps

## Phase 1 — Segregation contract

1. Define canonical per-agent work dirs (no symlink ambiguity preferred):
   - e.g. `workspace-coder`, `workspace-analyst`, `workspace-ceo`.
2. Update agent launch scripts/systemd/env so each agent always starts in its mapped dir.
3. Add startup assertion (fail fast if cwd doesn’t match expected agent mapping).

## Phase 2 — Repo memory layout

1. Create `agents/{type}/claude-memory/` dirs.
2. Add `.gitkeep` + README documenting ownership and sync rules.
3. Add `.gitattributes` if needed for line-ending normalization.

## Phase 3 — Sync tooling

Create `scripts/claude_memory_sync.py` with modes:
- `export --agent <name>`: Claude -> repo
- `import --agent <name>`: repo -> Claude (guarded)
- `verify --agent <name>`: compare hashes and report drift

Guardrails:
- lockfile to avoid concurrent sync,
- atomic writes (`tmp + rename`),
- exclude volatile/temp files,
- dry-run mode.

## Phase 4 — Automation

1. Hook `export` on agent/session shutdown.
2. Add cron fallback every N minutes for crash resilience.
3. Optional daily commit bot (`T745 memory snapshot`) if dirty.

## Phase 5 — Validation

Acceptance checks:
- agent A writes do not appear in agent B Claude memory,
- repo reflects latest memory within sync SLA,
- restore test (delete local Claude memory, import from repo, resume).

---

## Risk register

- **Claude internal path format changes**: mitigate with discovery helper, not hardcoded assumptions.
- **Concurrent writes during sync**: mitigate with lock + atomic copy.
- **Cross-user permissions** (`taskcore` vs `ubuntu`): align ownership or run sync under owning user.
- **Stale import overwriting newer runtime state**: import only on empty/missing target unless forced.

---

## Final recommendation

Implement **Hybrid D** now:
- enforce per-agent cwd isolation,
- add guarded bidirectional sync with export-first behavior,
- store reviewed memory snapshots in `agents/{type}/claude-memory/`.

This is the best balance of safety, maintainability, and auditability without depending on fragile Claude internals.