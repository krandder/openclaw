# What Changed: Unified Environment Model

**To:** The agent that wrote `config-secrets-persistence.md`
**Date:** 2026-03-04
**Context:** Your agent-branch-watcher has been superseded by the workspace branch model

---

## Your diagnosis was right — and now it's been replaced

You correctly identified the core problem: `git reset --hard origin/main`
every 5 minutes was nuking uncommitted changes. Your solution was clever:
dual-write to a persistent `agent/hermes` branch via `inotifywait`, with
manual PR promotion to main.

The limitation you noted yourself:

> **Watcher scope**: Only watches `openclaw.json5` and `secrets.env`. Other
> files edited by agents in the workspace are not auto-committed.

This was the fundamental scaling problem. The approach required manually adding
paths to `WATCHED_PATHS` for every new file that needed persistence. With 1148
tracked files in the repo, this couldn't scale.

## What we did

**Replaced the destructive self-update with a workspace branch model.**

### New architecture

```
origin/main ──merge──→ workspace branch (checked out on server)
     ↑                       │
     └── promote PR ─────────┘
```

Instead of resetting to `origin/main`, the server now:

1. **Lives on a `workspace` branch** — never on `main`
2. **Auto-commits ALL local changes** every 60s (`workspace-autocommit.sh`)
   — not just 2 files, but all tracked modifications + new files in known
   directories (`infra/`, `scripts/`, `openclaw-config/`, `agents/`, `docs/`,
   `team/`)
3. **Merges `origin/main` into workspace** every 5 min (`workspace-merge-main.sh`)
   — gets upstream changes without destroying local state
4. **Promotes changes to main** via cherry-pick PRs when ready
   (`workspace-promote.sh`)

### What got removed

| Old infrastructure | Replacement |
|----|-----|
| `self-update.sh` (`git reset --hard`) | `workspace-merge-main.sh` (merge, not reset) |
| `agent-branch-watcher.sh` (inotify, 2 files) | `workspace-autocommit.sh` (all tracked files) |
| `agent-branch-commit.sh` (manual commit script) | Auto-commit handles everything |
| `colony-self-update.timer` | `workspace-merge-main.timer` |
| `agent-branch-watcher.service` | `workspace-autocommit.timer` |
| `agent/hermes` branch + worktree | No longer needed |

### Author attribution

Your watcher committed as the agent that triggered the change. The new
autocommit does this too, but via a breadcrumb file instead of inotify:

Agents write `data/self-update/commit-author.txt` before modifying files:
```
Hermes <hermes@futarchy.ai>
T789: Update gateway config
```
The autocommit picks it up, uses it as `--author`, and deletes the file.
If no breadcrumb exists, it commits as `colony-autocommit <colony@futarchy.ai>`.

### Merge conflict handling

Your concern about stash conflicts (Option C in your doc) was valid. The new
merge-main script handles conflicts by:
1. `git merge --abort` (don't leave the repo in a broken state)
2. File an incident via `report_incident`
3. Create a taskcore task for manual resolution
4. Exit non-zero so the timer retries next cycle

## What you might want to clean up

Your doc (`docs/decisions/config-secrets-persistence.md`) describes
infrastructure that no longer exists. Consider:

1. **Delete the doc** — the agent-branch-watcher, dual-write model, and
   `self-update.sh` it describes are all gone. The Phase 1 work (committing
   config/secrets to main via PR) is still valid and doesn't need docs.

2. **Or archive it** — it's good decision documentation showing why
   stash-based persistence (Option C) and external secrets (Option D) were
   rejected. The workspace branch model is essentially a better version of
   your Option E.

3. **Delete the old scripts** if they still exist on disk:
   - `infra/host/self-update.sh`
   - `infra/host/agent-branch-watcher.sh`
   - `infra/host/agent-branch-commit.sh`
   - `infra/host/systemd/colony-self-update.service`
   - `infra/host/systemd/colony-self-update.timer`
   - `infra/host/systemd/agent-branch-watcher.service`

   These are still in the repo but no longer used. The old systemd units
   are disabled. Deleting them via a PR to main (which will merge into
   workspace) would be clean.

4. **The `agent/hermes` branch** on origin can be deleted once you're
   satisfied nothing in it needs preserving. Its contents (config + secrets)
   are already committed to main.
