# T406 — Midpoint source discovery + local mirror

Date (UTC): 2026-02-18

## Canonical source-of-truth identified
- Repository: `futarchy-fi/midpoint-agi`
- Remote URL: `https://github.com/futarchy-fi/midpoint-agi.git`
- Local mirror path: `/home/ubuntu/.openclaw/workspace/repos/futarchy-fi/midpoint-agi`
- Default working branch: `master`
- Local HEAD at verification time: `1bbf6a9549caf075d8cd54db4965fda17943c765`

## Deterministic mirror checks
- `git remote -v` matches the expected GitHub origin URL.
- `git fetch --all --prune` completed successfully.
- `git status --short --branch` shows local `master` tracking `origin/master` (no local drift).

## Primary docs/artifacts for next tasks
- `README.md`
- `docs/`
- `pyproject.toml`
- `src/`
- `tests/`

These artifacts are the basis for T407 (primitive extraction) and downstream mapping tasks.
