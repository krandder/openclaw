# Garbage Collection Agent Plan

A scheduled agent that sweeps the codebase for dead code, stale config, and orphaned files — then creates PRs to clean them up automatically.

## Why

OpenAI's harness engineering insight: **hygiene agents that PR cleanup automatically are more effective than cleanup tasks assigned to humans or agents.** Humans forget. Task backlogs grow. But a GC agent that runs weekly and files focused PRs creates steady, automatic pressure to shrink technical debt.

We currently have:
- ~52 known policy violations tracked in an allowlist (T887)
- Cleanup tasks T882-T886 that depend on human scheduling
- 175 archived scripts but still ~10 zombie scripts in `scripts/` that should have been archived
- 12 dead systemd unit files still in `infra/host/systemd/` despite manifest marking them `dead`
- Cross-references from live code to dead systems (taskmaster, dashboard-watchdog, etc.)
- No automated mechanism to detect or fix any of this

The GC agent replaces the pattern of "notice debt → file a task → wait for someone to do it" with "detect debt → create a PR → merge it."

## Current Debt Inventory

Measured against the live codebase (2026-03-05):

### Dead Systemd Unit Files (12 files)

Unit files in `infra/host/systemd/` where `infrastructure-manifest.yaml` says `expected: dead`:

| File | Status | Should |
|------|--------|--------|
| `dashboard-watchdog.service` | dead | Archive or delete |
| `dashboard-watchdog.timer` | dead | Archive or delete |
| `gateway-degradation-watchdog.service` | dead | Archive or delete |
| `gateway-degradation-watchdog.timer` | dead | Archive or delete |
| `housekeeping-instance.service` | dead | Archive or delete |
| `housekeeping-instance.timer` | dead | Archive or delete |
| `claude-telegram-bot.service` | dead | Keep (bot exists, just disabled) |
| `codex-telegram-bot.service` | dead | Keep (bot exists, just disabled) |
| `openclaw-chromium.service` | dead | Archive or delete |
| `whatsapp-personal-listener.service` | dead | Archive or delete |
| `snapshot-link-signer-dashboard.service` | dead | Archive or delete |
| `pnk-arb-bot.service` | dead | Keep (intentionally disabled, may re-enable) |

**9 unit files** should be archived (3 kept intentionally).

### Zombie Scripts (not yet archived)

Scripts in `scripts/` that reference only archived systems:

| Script | References | Callers | Action |
|--------|-----------|---------|--------|
| `taskmaster_spawn_wrapper.py` | `.taskmaster/tasks/tasks.json` | 0 live callers | Archive |
| `taskmaster_update_status.py` | `.taskmaster/tasks/tasks.json` | 0 live callers | Archive |
| `task_log_append.py` | `TASK_LOG.md` (archived) | 0 live callers | Archive |
| `task_state_export.py` | `.taskmaster/tasks/tasks.json` | config.py import | Fix or archive |
| `task_update.py` | `.taskmaster/tasks/tasks.json` (broken) | AGENTS.md references | Fix (T884) or archive |

### Cross-References to Dead Systems

Live files referencing dead/archived systems:

| Live file | Dead reference | Type |
|-----------|---------------|------|
| `scripts/dashboard/config.py` | `.taskmaster/tasks/tasks.json` | Path constant |
| `scripts/dashboard/queries.py` | `taskmaster_spawn_wrapper`, `taskmaster_update_status` | Import/reference |
| `scripts/recovery_audit_sink.py` | `taskmaster_spawn_wrapper`, `taskmaster_update_status` | References |
| `scripts/task_daily_summary.py` | `in_progress`, `changes_requested` underscore statuses | Status forms |
| `AGENTS.md` | `task_update.py` (broken), `.taskmaster/` directory | Instructions |

### Policy Lint Allowlist Violations (~52)

These are tracked by the policy linter (T887) and cleaned up by T882-T886. The GC agent monitors them and can auto-fix simple cases (e.g., status string replacements).

## Design

### Architecture

```
scripts/gc/                        — GC agent components
├── sweep.py                       — Main sweep orchestrator (~200 LOC)
├── detectors/                     — One detector per debt category
│   ├── dead_units.py              — Systemd units marked dead in manifest
│   ├── zombie_scripts.py          — Scripts referencing only archived systems
│   ├── stale_allowlist.py         — Policy lint allowlist entries with no matching violation
│   ├── orphan_data.py             — Data files not read by any live script
│   ├── dead_crossrefs.py          — Live code referencing dead scripts/services
│   └── archive_cleanup.py         — .archive/ entries older than 90 days with 0 references
└── gc_report.py                   — Generates human-readable report
```

### How It Works

```
┌─────────────────────────────────────┐
│  Weekly cron / taskcore schedule    │
│  python3 scripts/gc/sweep.py       │
└──────────────┬──────────────────────┘
               │
               ▼
┌─────────────────────────────────────┐
│  Run all detectors                  │
│  Each returns: [{file, issue, fix}] │
└──────────────┬──────────────────────┘
               │
               ▼
┌─────────────────────────────────────┐
│  Group findings by fix type         │
│  (archive, delete, edit, replace)   │
└──────────────┬──────────────────────┘
               │
               ├──► Simple fixes (archive, delete, string replace):
               │    Create branch → apply fix → open PR
               │
               └──► Complex fixes (rewrite, refactor):
                    Create taskcore task with findings
```

### Detector Details

#### 1. `dead_units` — Dead systemd unit files

**Input:** `infra/infrastructure-manifest.yaml` + `infra/host/systemd/*.{service,timer}`

**Logic:**
```python
for unit_file in systemd_dir.glob("*.service"):
    manifest_entry = find_in_manifest(unit_file.name)
    if manifest_entry and manifest_entry["expected"] == "dead":
        # Check keep-list (bots that exist but are disabled, arb bot, etc.)
        if unit_file.name not in KEEP_LIST:
            yield Finding(file=unit_file, issue="dead_unit", fix="archive")
```

**Keep list:** Unit files for services that are intentionally disabled but may be re-enabled:
- `claude-telegram-bot.service` (dormant bot, not dead)
- `codex-telegram-bot.service` (dormant bot, not dead)
- `pnk-arb-bot.service` (intentionally disabled for safety)

**Fix:** `git mv infra/host/systemd/{file} .archive/systemd/{file}`

#### 2. `zombie_scripts` — Scripts referencing only archived systems

**Input:** All `scripts/*.py` files (not in tests/)

**Logic:**
```python
for script in scripts_dir.glob("*.py"):
    imports = extract_imports(script)
    references = extract_string_literals(script)

    # Check if script references ONLY dead systems
    dead_refs = [r for r in references if is_dead_reference(r)]
    live_refs = [r for r in references if is_live_reference(r)]

    if dead_refs and not live_refs:
        yield Finding(file=script, issue="zombie_script", fix="archive")
    elif dead_refs and live_refs:
        yield Finding(file=script, issue="mixed_refs", fix="task")  # needs human
```

**Dead reference indicators:**
- `.taskmaster/tasks/tasks.json`
- `TASK_LOG.md` (archived)
- `taskmaster_spawn` (archived function)
- `task-executor` (dead service)

**Fix:** `git mv scripts/{file} .archive/scripts/{file}`

#### 3. `stale_allowlist` — Policy linter allowlist entries

**Input:** `scripts/lint/allowlist.json` (created by T887)

**Logic:** Run `python3 scripts/lint/policy_lint.py --all --check-allowlist` and parse output for stale entries.

**Fix:** Remove stale entries from `allowlist.json`.

#### 4. `orphan_data` — Data files not referenced by live code

**Input:** All `data/*.json` files, all `scripts/*.py` and `scripts/*.sh` files

**Logic:**
```python
data_files = set(data_dir.rglob("*.json"))
referenced = set()

for code_file in chain(scripts_dir.rglob("*.py"), scripts_dir.rglob("*.sh")):
    content = code_file.read_text()
    for data_file in data_files:
        if data_file.name in content or data_file.stem in content:
            referenced.add(data_file)

orphans = data_files - referenced
# Filter: keep recent files (<30 days), keep known state files
for orphan in orphans:
    if orphan.stat().st_mtime < (now - 90_days):
        yield Finding(file=orphan, issue="orphan_data", fix="archive")
```

**Safety:** Only flag files older than 90 days. Never delete — always archive.

#### 5. `dead_crossrefs` — Live code referencing dead things

**Input:** All live `scripts/*.py` files

**Logic:** Search for imports/references to archived scripts or dead services. These can't be auto-fixed (the reference needs to be replaced with the new API), so they create taskcore tasks.

**Fix:** Create a taskcore task describing the dead reference and the replacement.

#### 6. `archive_cleanup` — Old archive entries

**Input:** `.archive/` directory

**Logic:** Find entries older than 180 days with zero references from live code. These are safe to permanently delete (they exist in git history).

**Fix:** `git rm .archive/{file}` — but only proposed, never auto-applied. This is the one detector that creates a task for human review rather than a PR.

### Execution Modes

```bash
# Mode 1: Report only (default) — shows findings, no changes
python3 scripts/gc/sweep.py

# Mode 2: Fix simple issues — creates branch + PR for auto-fixable findings
python3 scripts/gc/sweep.py --fix

# Mode 3: Report to file — writes JSON report for dashboard
python3 scripts/gc/sweep.py --report

# Mode 4: Single detector — run one detector only
python3 scripts/gc/sweep.py --detector dead_units

# Mode 5: Dry run of fixes — shows what would change without creating branch/PR
python3 scripts/gc/sweep.py --fix --dry-run
```

### Output Format

**Report mode** (stdout or `data/gc-report.json`):

```
=== GC SWEEP REPORT (2026-03-10) ===

dead_units: 9 findings
  infra/host/systemd/dashboard-watchdog.service → archive
  infra/host/systemd/dashboard-watchdog.timer → archive
  infra/host/systemd/gateway-degradation-watchdog.service → archive
  ...

zombie_scripts: 3 findings
  scripts/taskmaster_spawn_wrapper.py → archive
  scripts/taskmaster_update_status.py → archive
  scripts/task_log_append.py → archive

dead_crossrefs: 5 findings
  scripts/dashboard/config.py:15 → references .taskmaster/tasks/tasks.json
  scripts/dashboard/queries.py:42 → imports taskmaster_spawn_wrapper
  ...

stale_allowlist: 0 findings
orphan_data: 0 findings
archive_cleanup: 0 findings

Total: 17 findings (12 auto-fixable, 5 need tasks)
```

**Fix mode** creates a PR:

```
Branch: gc/sweep-2026-03-10
PR title: "GC sweep: archive 12 dead files"
PR body:
  ## Automated garbage collection

  ### Archived (dead systemd units)
  - dashboard-watchdog.service → .archive/systemd/
  - dashboard-watchdog.timer → .archive/systemd/
  ...

  ### Archived (zombie scripts)
  - taskmaster_spawn_wrapper.py → .archive/scripts/
  ...

  ### Tasks created (need human review)
  - T891: Fix dead cross-references in dashboard/config.py
  ...

  Generated by `scripts/gc/sweep.py`. Review before merging.
```

### PR Creation

The GC agent uses `gh` CLI to create PRs:

```python
def create_gc_pr(findings: list[Finding], date: str) -> str:
    branch = f"gc/sweep-{date}"
    subprocess.run(["git", "checkout", "-b", branch, "main"])

    for f in findings:
        if f.fix == "archive":
            dest = Path(".archive") / f.file.relative_to(WORKSPACE)
            dest.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["git", "mv", str(f.file), str(dest)])

    subprocess.run(["git", "commit", "-m", f"gc: archive {len(findings)} dead files"])
    subprocess.run(["git", "push", "-u", "origin", branch])

    result = subprocess.run(
        ["gh", "pr", "create", "--title", f"GC sweep: archive {len(findings)} dead files",
         "--body", format_pr_body(findings)],
        capture_output=True, text=True
    )
    return result.stdout.strip()  # PR URL
```

### Scheduling

Two options (both viable, pick one during implementation):

**Option A: Cron + script (simpler)**
```bash
# Weekly Monday 08:00 BRT
0 11 * * 1  python3 /home/ubuntu/.openclaw/workspace/scripts/gc/sweep.py --fix >> /tmp/gc-sweep.log 2>&1
```

Add to `infra/infrastructure-manifest.yaml` cron section.

**Option B: Taskcore recurring task**

Create a template task that the dispatcher re-creates weekly. The coder agent runs the sweep and creates the PR as part of its task execution. This gives better visibility (task shows up on dashboard) but adds dispatcher complexity.

**Recommendation:** Option A initially. Simple cron, no dispatcher changes. The GC sweep is a mechanical operation that doesn't need agent intelligence — it runs detectors, applies fixes, creates a PR. If we later want the agent to make judgment calls (e.g., deciding whether a mixed-reference script should be refactored), upgrade to Option B.

### Interaction with Existing Systems

| System | Interaction |
|--------|------------|
| **Policy linter** (T887) | GC reads the allowlist for stale entries. Does NOT duplicate policy lint — only checks allowlist staleness. |
| **Drift reconciler** | GC reads `infrastructure-manifest.yaml` for dead unit detection. Does NOT duplicate drift checks — drift reconciler checks live state, GC checks repo files. |
| **Watchdog** | No interaction. Watchdog checks runtime health; GC checks code hygiene. |
| **Cleanup tasks** (T882-T886) | GC can auto-fix some violations that these tasks track. As GC archives files, the corresponding allowlist entries become stale → policy linter catches them → GC removes them. Virtuous cycle. |
| **workspace-autocommit** | GC creates a separate branch and PR. It does NOT commit to workspace branch. No conflict. |

### Safety

1. **Never delete, always archive.** The `.archive/` directory preserves files. Git history provides additional safety net.
2. **Never modify live code automatically.** The GC only moves files (archive) or edits config files (allowlist pruning). Code that needs logic changes creates a taskcore task instead.
3. **Keep list.** Certain files are explicitly protected from archival (dormant bots, intentionally disabled services).
4. **Dry run default.** `--fix` must be explicitly passed. Default mode is report-only.
5. **PR review required.** Even auto-fix PRs go through the normal PR review process. Nothing merges without human approval.
6. **Age threshold.** Orphan data detector only flags files older than 90 days. Archive cleanup only flags entries older than 180 days.

## Implementation Steps

1. Create `scripts/gc/` directory structure
2. Implement `sweep.py` orchestrator (~200 LOC)
3. Implement `dead_units` detector (~60 LOC) — cross-reference manifest with systemd dir
4. Implement `zombie_scripts` detector (~80 LOC) — find scripts with only dead references
5. Implement `stale_allowlist` detector (~30 LOC) — depends on policy linter (T887)
6. Implement `dead_crossrefs` detector (~70 LOC) — find live→dead references
7. Implement `orphan_data` detector (~60 LOC) — find unreferenced data files
8. Implement `archive_cleanup` detector (~40 LOC) — find ancient archive entries
9. Implement `gc_report.py` for dashboard-friendly JSON output (~50 LOC)
10. Implement PR creation logic in sweep.py (~60 LOC)
11. Run first sweep in report mode, review findings
12. Run first `--fix` sweep, review the PR
13. Add cron entry + manifest entry
14. Add `data/gc-report.json` to dashboard (optional future widget)

**Dependencies:**
- Step 5 depends on T887 (policy linter) for allowlist integration
- Steps 1-4, 6-8 have no dependencies and can be built immediately

## Success Criteria

- `python3 scripts/gc/sweep.py` runs in <10 seconds and reports all categories
- `python3 scripts/gc/sweep.py --fix` creates a clean PR with archived files
- Dead systemd units (9 files) are archived in first sweep
- Zombie scripts (3+ files) are archived in first sweep
- Dead cross-references create taskcore tasks with clear descriptions
- Weekly cron produces a report at `data/gc-report.json`
- No false positives in first sweep (every finding is genuine debt)
- Keep list prevents archival of intentionally disabled services

## Estimated Effort

| Component | LOC | Effort |
|-----------|-----|--------|
| Orchestrator + report | ~250 | 30 min |
| 6 detectors | ~340 | 60 min |
| PR creation logic | ~60 | 15 min |
| First sweep + review | — | 15 min |
| Cron + manifest | — | 5 min |
| **Total** | **~650** | **~2 hours** |

## Future Extensions

1. **Dashboard widget** — show GC report trends (findings over time, should trend toward zero)
2. **Auto-merge** — if a GC PR only archives files (no code edits), auto-merge after 24h with no objections
3. **Agent-driven refactoring** — upgrade to taskcore recurring task (Option B) for complex fixes that need agent intelligence
4. **Cross-repo** — extend to `core/` nested repo (detect dead TypeScript modules, unused exports)
5. **Dependency graph** — build a full import graph to detect truly unreachable code (not just dead references)
