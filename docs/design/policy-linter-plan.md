# Policy Linter Plan

Mechanical enforcement of the No Legacy Code policy via `scripts/lint/policy_lint.py` and a git pre-commit hook.

## Why

The no-legacy-code policy (docs/policy/no-legacy-code.md) is currently words in a file. Nothing stops an agent from writing `try: taskcore_api() except: read_old_json()` and committing it. OpenAI's harness engineering insight: **rules that aren't mechanically enforced aren't rules — they're suggestions.**

The linter catches violations at commit time and prints an actionable fix message. Agents see the error, learn the constraint, and fix it before the commit lands.

## Current Violation Baseline

Measured against the live codebase (2026-03-05), excluding `.archive/`, `node_modules/`, `dist/`, `.git/`, docs/design plan files:

| Rule | Violations | Key files |
|------|-----------|-----------|
| Banned paths (`.taskmaster/tasks/tasks.json`) | 4 | config.py, task_state_export.py, taskmaster_spawn_wrapper.py, taskmaster_update_status.py |
| Underscore statuses (`in_progress`) | 8 | task_update.py, tasks.py, task_daily_summary.py, task-update-bridge.py |
| Underscore statuses (`changes_requested`) | 11 | task_update.py, task_daily_summary.py, task-update-bridge.py, dispatcher.ts, http.ts |
| Legacy/fallback comments | 10 | queries.py, dashboard-api.ts, townhall_bond_migrate.py |
| Imports from .archive/ | 0 | clean |
| Dead service references | 0 | clean |
| Dual-format task loading | 18+ | task_update.py, tasks.py, task_state_export.py, queries.py, task_daily_summary.py |
| Taskmaster fallback pattern | 1 | task_state_export.py |
| **Total** | **~52** | |

These existing violations are tracked via an allowlist. The linter blocks NEW violations immediately. As cleanup tasks (T882-T886) fix violations, allowlist entries are removed.

## Design

### Architecture

```
scripts/lint/policy_lint.py    — The linter (single file, stdlib only, ~300 LOC)
scripts/lint/allowlist.json    — Known violations pending cleanup (file:line → ticket)
.git/hooks/pre-commit          — Runs linter on staged files
```

No external dependencies. The linter uses only Python stdlib (`re`, `json`, `pathlib`, `sys`, `subprocess`).

### Execution Modes

```bash
# Mode 1: Check staged files only (pre-commit hook)
python3 scripts/lint/policy_lint.py --staged

# Mode 2: Check entire codebase (CI / manual sweep)
python3 scripts/lint/policy_lint.py --all

# Mode 3: Check specific files
python3 scripts/lint/policy_lint.py scripts/task_update.py scripts/delegate.py

# Mode 4: Update allowlist (record current violations as known)
python3 scripts/lint/policy_lint.py --all --update-allowlist
```

### Exit Codes

- `0` — No violations (or all violations are in the allowlist)
- `1` — New violations found (blocks commit)
- `2` — Allowlist entry has no matching violation (stale — violation was fixed, remove the entry)

Exit code 2 (stale allowlist) also blocks the commit. This forces cleanup of the allowlist as violations are fixed — you can't silently leave dead entries.

## Rules

### Rule 1: `banned_path` — No references to archived file locations

**Pattern:** Literal string matches in code (not comments-only files).

```python
BANNED_PATHS = [
    ".taskmaster/tasks/tasks.json",
    ".taskmaster/tasks/",
    "logs/task-executor.log",
]
```

**Fix message:**
```
POLICY: Reference to archived path '.taskmaster/tasks/tasks.json' at {file}:{line}.
The taskmaster system is archived. Use the taskcore HTTP API (port 18800) instead.
See: docs/policy/no-legacy-code.md
```

**Excludes:** `.archive/`, `docs/design/`, `docs/policy/`, `*.md` files, `infra/infrastructure-manifest.yaml`.

### Rule 2: `banned_status` — No underscore status forms

**Pattern:** String literals containing `in_progress` or `changes_requested` as status values.

```python
BANNED_STATUSES = [
    ("in_progress", "in-progress"),
    ("changes_requested", "changes-requested"),
]
```

**Detection:** Match `"in_progress"` or `'in_progress'` as string literals. Exclude variable names like `in_progress_count` by requiring quotes around the value.

**Fix message:**
```
POLICY: Underscore status form 'in_progress' at {file}:{line}.
Use hyphenated form 'in-progress' instead. Change all producers and consumers together.
See: docs/policy/no-legacy-code.md
```

**Excludes:** `.archive/`, `docs/`, test files, `core/core/` (core state machine is separate domain — see Decision section below).

### Rule 3: `banned_comment` — No legacy/fallback language in code comments

**Pattern:** Lines that are comments (`#`, `//`, `/*`, `*`) containing banned words.

```python
BANNED_COMMENT_WORDS = [
    r"\blegacy\b",
    r"\bfallback\b",
    r"\bbackward.compat",
    r"\bdeprecated\b",
    r"\bjust.in.case\b",
    r"\bold.format\b",
    r"\bold.style\b",
]
```

**Why comments matter:** Comments containing "legacy" or "fallback" indicate code that the author KNOWS is legacy or a fallback but kept anyway. The comment is a confession. If you're writing a comment that says "legacy fallback," you should be deleting the code instead.

**Fix message:**
```
POLICY: Comment contains '{word}' at {file}:{line}.
If the code IS legacy/fallback, delete it instead of commenting about it.
If the code is NOT legacy/fallback, use a different word.
See: docs/policy/no-legacy-code.md
```

**Excludes:** `docs/`, `.archive/`, policy docs, `MEMORY.md`, `AGENTS.md`, `CLAUDE.md`, changelog/history files.

**Note:** This rule catches function names like `canonicalize_legacy_rows` too, since the function name appears on the `def` line which isn't a comment. We only flag comments. The function itself is flagged by other rules (it's dead code from the townhall migration).

### Rule 4: `banned_import` — No imports from .archive/

**Pattern:** Import statements referencing `.archive` or `archive/` path components.

```python
# Python
r"^\s*(from|import)\s+.*\.archive",
r"^\s*(from|import)\s+.*archive\.",
# JS/TS
r"(require|import)\s*\(.*archive",
r"from\s+['\"].*archive",
```

**Fix message:**
```
POLICY: Import from archived module at {file}:{line}.
Archived code should not be imported. If you need this functionality, reimplement it.
See: docs/policy/no-legacy-code.md
```

**Currently clean** (0 violations). This rule prevents regression.

### Rule 5: `banned_service` — No references to dead services

**Pattern:** Literal strings for services that no longer exist.

```python
BANNED_SERVICES = [
    "task-executor.mjs",
    "task-executor.service",
    "wa_personal.mjs",
    "dashboard_watchdog.py",
    "gateway_degradation_watchdog.py",
    "telegram_claude_bot.py",
    "telegram_codex_bot.py",
]
```

**Fix message:**
```
POLICY: Reference to dead service '{service}' at {file}:{line}.
This service no longer exists. Remove the reference.
See: docs/policy/no-legacy-code.md
```

**Excludes:** `.archive/`, `docs/design/`, `infra/infrastructure-manifest.yaml` (manifest tracks dead entries explicitly during cleanup).

**Currently clean** in code (0 violations). References exist only in docs/plans. This rule prevents regression.

### Rule 6: `dual_format` — No dual-format task loading

**Pattern:** The specific anti-pattern of supporting both list and nested dict format for tasks.json:

```python
DUAL_FORMAT_PATTERNS = [
    # The nested-dict accessor for old taskmaster format
    r'\.get\(\s*["\']master["\']\s*(?:,\s*\{\})?\s*\)\s*\.get\(\s*["\']tasks["\']',
]
```

**Fix message:**
```
POLICY: Dual-format task loading pattern at {file}:{line}.
The '.get("master", {}).get("tasks")' pattern supports the archived taskmaster format.
Load tasks from the taskcore HTTP API (GET http://127.0.0.1:18800/tasks) instead.
See: docs/policy/no-legacy-code.md
```

**Excludes:** `.archive/`, `core/middle/migrate.ts` (one-time migration script, will be archived by T882).

### Rule 7: `taskmaster_fallback` — No try/except fallback to taskmaster

**Pattern:** Code that catches exceptions from a taskcore API call and falls back to reading `.taskmaster` or `tasks.json`.

This is hard to detect mechanically with regex alone. Instead, detect the specific function pattern:

```python
# Detect proximity: "taskcore" or "18800" or "/tasks" within 15 lines of ".taskmaster" or "tasks.json"
TASKMASTER_FALLBACK_PATTERNS = [
    # Direct fallback pattern: except block followed by taskmaster read
    r'except.*:\s*\n.*\.taskmaster|tasks\.json',
]
```

**Implementation:** For this rule, use a sliding-window approach: scan 20-line windows for co-occurrence of taskcore indicators AND taskmaster indicators. If both appear in the same window, flag it.

**Fix message:**
```
POLICY: Taskcore-to-taskmaster fallback pattern at {file}:{line}.
Do not fall back to .taskmaster/tasks/tasks.json when the taskcore API fails.
Let the failure propagate — if taskcore is down, the operation should fail loudly.
See: docs/policy/no-legacy-code.md
```

## Allowlist

The allowlist is a JSON file that records known violations pending cleanup:

```json
{
  "_comment": "Known policy violations pending cleanup. Remove entries as violations are fixed.",
  "violations": [
    {
      "file": "scripts/dashboard/config.py",
      "line": 15,
      "rule": "banned_path",
      "pattern": ".taskmaster/tasks/tasks.json",
      "ticket": "T886",
      "added": "2026-03-05"
    },
    {
      "file": "scripts/task_update.py",
      "line": 254,
      "rule": "banned_status",
      "pattern": "in_progress",
      "ticket": "T885"
    }
  ]
}
```

**Matching logic:** A violation is allowlisted if the file path matches AND the rule matches. Line numbers are advisory (they drift as code changes) — matching is by file + rule + pattern. If the same file has the same rule violation on a different line, it's still covered.

**Staleness detection:** When `--all` runs and an allowlisted file no longer has the violation, the entry is stale. Exit code 2 forces removal. This keeps the allowlist honest.

### Initial Allowlist Population

Run `python3 scripts/lint/policy_lint.py --all --update-allowlist` once to snapshot all current violations. This produces `scripts/lint/allowlist.json` with ~52 entries. From that point forward, NEW violations are blocked.

## Pre-Commit Hook

### Installation

```bash
#!/bin/sh
# .git/hooks/pre-commit
# Policy linter — blocks commits that introduce new policy violations.

# Skip if running in autocommit context (autocommit.sh uses --no-verify)
# This hook only fires for interactive/agent commits.

STAGED_FILES=$(git diff --cached --name-only --diff-filter=ACM)
if [ -z "$STAGED_FILES" ]; then
    exit 0
fi

# Run linter on staged files
python3 scripts/lint/policy_lint.py --staged
exit $?
```

### Why --staged, not --all

The pre-commit hook only checks files being committed. This is fast (~50ms) and only blocks the author's own violations. Running `--all` on every commit would flag violations in unrelated files that the committer didn't touch.

### Interaction with workspace-autocommit.sh

The autocommit timer already uses `--no-verify` (line 87 of `workspace-autocommit.sh`). The pre-commit hook does NOT fire for autocommits. This is correct — autocommits stage whatever is on disk, including work-in-progress that may temporarily violate policy. The hook only fires for explicit `git commit` by agents or humans.

### Installation Automation

Add to `infra/host/setup.sh` (or `bootstrap.sh`):

```bash
# Install policy linter pre-commit hook
HOOK_PATH="${WORKSPACE}/.git/hooks/pre-commit"
cat > "$HOOK_PATH" << 'HOOKEOF'
#!/bin/sh
STAGED_FILES=$(git diff --cached --name-only --diff-filter=ACM)
[ -z "$STAGED_FILES" ] && exit 0
python3 scripts/lint/policy_lint.py --staged
HOOKEOF
chmod +x "$HOOK_PATH"
```

Also install in the `core/` nested repo for taskcore PRs:

```bash
CORE_HOOK="${WORKSPACE}/core/.git/hooks/pre-commit"
cat > "$CORE_HOOK" << 'HOOKEOF'
#!/bin/sh
STAGED_FILES=$(git diff --cached --name-only --diff-filter=ACM)
[ -z "$STAGED_FILES" ] && exit 0
cd "$(git rev-parse --show-toplevel)/.."
python3 scripts/lint/policy_lint.py --staged --root core/
HOOKEOF
chmod +x "$CORE_HOOK"
```

## Decisions

### `changes_requested` in taskcore core

The taskcore state machine uses `changes_requested` as a review verdict value in `core/middle/dispatcher.ts` and `core/middle/http.ts`. This is a domain model constant, not a legacy status form.

**Decision:** Allowlist the taskcore core files for Rule 2 (`banned_status`). The status normalization policy applies to the SCRIPTS layer (where `in_progress`/`changes_requested` are legacy CLI argument names). The core state machine can use whatever internal naming it wants — the policy is about the interface between systems, not internal domain values.

If we later decide to standardize the core to hyphenated forms too, that's a separate core-internal refactor.

### `fallback` as a variable name

The word `fallback` appears in variable names like `fallback_file` in `queries.py` (the state snapshot resilience pattern). This is NOT a policy violation — the state snapshot fallback (live → lastgood → memory cache) is an acceptable resilience pattern for live serving.

**Decision:** Rule 3 (`banned_comment`) only flags COMMENTS, not code. Variable names containing `fallback` are not flagged. If the variable exists because of a legacy fallback pattern, the code using it will be caught by other rules (Rule 6, Rule 7).

### Townhall legacy migration

`townhall_bond_migrate.py` has functions named `canonicalize_legacy_rows` and `_read_legacy_rows`. These are one-time migration scripts.

**Decision:** Allowlist these in `townhall_bond_migrate.py`. They will be archived when the townhall bond cleanup happens (Phase 12 of the no-legacy-policy-plan).

## Output Format

When violations are found, the linter outputs:

```
=== POLICY LINT FAILED ===

scripts/foo.py:42: [banned_status] Underscore status 'in_progress'.
  FIX: Use 'in-progress' (hyphenated). Change all producers and consumers together.

scripts/bar.py:17: [banned_path] Reference to '.taskmaster/tasks/tasks.json'.
  FIX: Use the taskcore HTTP API (port 18800) instead.

2 violation(s) found. See docs/policy/no-legacy-code.md.
```

When all violations are allowlisted:

```
policy_lint: 3 known violation(s) in allowlist (pending cleanup). 0 new violations. OK.
```

When an allowlist entry is stale:

```
=== POLICY LINT: STALE ALLOWLIST ===

Allowlist entry no longer matches: scripts/old.py [banned_path] '.taskmaster/tasks/tasks.json'
  This violation was fixed! Remove the entry from scripts/lint/allowlist.json.

1 stale allowlist entry. Run: python3 scripts/lint/policy_lint.py --all --prune-allowlist
```

## Future: CI Integration

When CI is added to colony/taskcore PRs (a separate task):

```yaml
# .github/workflows/policy.yml
name: Policy Lint
on: [pull_request]
jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: python3 scripts/lint/policy_lint.py --all
```

This runs `--all` (not `--staged`) because CI checks the full codebase. The allowlist still applies — only NEW violations fail the check.

## Future: Hygiene Sweep Cron

A periodic cron (weekly) that runs `--all` and reports results:

```bash
# crontab entry
0 9 * * 1  python3 /home/ubuntu/.openclaw/workspace/scripts/lint/policy_lint.py --all --report
```

`--report` mode: instead of failing on violations, counts them and writes a summary to `data/policy-lint-report.json`. The watchdog or a dashboard widget can display the trend. The goal is to see the violation count decrease over time as cleanup tasks complete.

## Implementation Steps

1. Create `scripts/lint/` directory
2. Write `scripts/lint/policy_lint.py` (~300 LOC) with all 7 rules
3. Run `--all --update-allowlist` to snapshot current violations
4. Review allowlist, add ticket references (T882-T886)
5. Install pre-commit hook in both repos
6. Test: make a commit that introduces a new violation → verify it's blocked
7. Test: make a clean commit → verify it passes
8. Test: fix one allowlisted violation → verify stale detection works
9. Add to `infra/host/setup.sh` for hook auto-installation

## Success Criteria

- `python3 scripts/lint/policy_lint.py --all` exits 0 (all violations allowlisted)
- New violations in staged files are blocked by pre-commit hook
- Fixing a violation and not removing its allowlist entry is caught (stale detection)
- Error messages tell agents exactly what to do
- Autocommit timer is unaffected (uses `--no-verify`)
- No external dependencies (stdlib only)
