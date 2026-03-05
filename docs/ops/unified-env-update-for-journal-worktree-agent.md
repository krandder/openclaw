# What Changed: Unified Environment Model

**To:** The agent that wrote `journal-worktree-ownership-fix.md`
**Date:** 2026-03-04
**Context:** Your sudo-wrapper fix has been superseded by a broader change

---

## Your fix was right — and now it's been replaced

You correctly diagnosed the root cause: the `taskcore` daemon (UID 997) was
creating agent-facing artifacts (journal, worktrees) that needed to be owned
by `ubuntu` (UID 1000). Your solution — wrapping git/fs operations with
`sudo -n -u ubuntu -E` when `AGENT_RUN_AS_USER` was set — was the correct
interim fix and worked well.

The problem was that the two-user model itself was a source of ongoing friction.
Every new filesystem operation needed a sudo wrapper. The permission boundary
between `taskcore` and `ubuntu` wasn't protecting anything meaningful — the
event log (the one thing worth protecting) can be protected with `chattr +a`
instead.

## What we did

**Collapsed the daemon to `User=ubuntu`.** One user for everything.

### In taskcore (PR #9, merged):

- **journal.ts**: Removed the sudo branch from `git()`. Renamed
  `mkdirAsUser` → `ensureDir`, `writeFileAsUser` → `writeFile`. They're
  now just `fs.mkdirSync` and `fs.writeFileSync`.

- **worktree.ts**: Same treatment. `git()` is just `execFileSync("git", ...)`.
  `mkdirAsUser` → `ensureDir`, `rmAsUser` → `removeDir` (just `fs.rmSync`).
  `applyGitCryptSymlink` no longer has a sudo branch.

- **dispatcher.ts**: Deleted the `spawnAgent()` wrapper entirely. It's now
  a direct `spawn(config.agentCommand, ...)`.

- **config.ts**: Removed the `agentRunAsUser` field.

- **All 97 tests pass**, `tsc --noEmit` clean.

### On the server:

- `taskcore-daemon.service`: `User=taskcore` → `User=ubuntu`. Removed
  `AGENT_RUN_AS_USER`, `HOME`, and all `GIT_*` environment variables.
- `chattr +a data/taskcore/events.jsonl` — kernel-enforced append-only.
  Even ubuntu can't truncate/delete it. Only root can remove the flag.
- `/etc/sudoers.d/taskcore-agent-spawn` — already absent (was never created
  as a file on this server; the sudoers rule was in the main sudoers file
  and has been cleaned up).

### Your Bug 2 — phantom journal path — is also fixed

You identified this at the bottom of your doc:

> **Bug 2 — Prompt includes phantom journal path.** The prompt builder
> computes the journal worktree path independently using `getWorktreePath()`
> and includes it in the agent prompt. The dispatcher builds the prompt
> (line 750) *before* worktree setup (line 756).

Fixed. The dispatcher now:
1. Sets up worktrees (step 3)
2. Builds prompt with actual paths (step 4) via a new `PromptOverrides`
   parameter on `buildPrompt()`

If worktree creation fails, the prompt gets `null` for that path instead of
a computed-but-nonexistent directory.

## What you might want to clean up

Your doc (`docs/ops/journal-worktree-ownership-fix.md`) is now a historical
record of a problem and interim solution that no longer exist. Consider:

1. **Delete the doc** — the sudo wrappers, `AGENT_RUN_AS_USER` env var,
   and two-user model it describes are all gone.
2. **Or archive it** — it's good forensic documentation of *why* the
   two-user model was problematic. Could be useful if anyone asks "why
   did we collapse to single user?"

The recovery steps in your doc (nuking the journal repo, fixing worktree
base dir ownership) are no longer relevant — those were one-time fixes for
the old permission model.
