# No Legacy Code Policy — Adoption Plan

## The Policy

Three rules that apply to ALL code in `futarchy-fi/colony` and `futarchy-fi/taskcore`:

### Rule 1: NO LEGACY CODE

When code is superseded, delete it in the same change. Don't keep old implementations alongside new ones. Don't rename to `_old_*` or `_deprecated_*`. Don't comment out. Git preserves history — use it.

### Rule 2: NO FALLBACK LOGIC

One code path per operation. When it fails, fail loudly. Never silently degrade to an old path. No `try: new_way() except: old_way()`. No multi-path file discovery chains. No format sniffing to support two data shapes.

**What this does NOT prohibit:**
- Handling legitimately missing data (`if not file.exists(): return default()`) — a file that doesn't exist yet is a valid state, not an "old format"
- Error handling that fails loudly (`except ConnectionError: raise RuntimeError("daemon not running")`)
- Retry logic for transient failures (network timeouts, lock contention)

### Rule 3: NO BACKWARD COMPATIBILITY

When you change a format or interface, change ALL producers AND consumers in the same change. No migration shims, no format converters, no version detection, no normalizer maps. This works because there are no external consumers — we control both sides of every interface.

**What this does NOT prohibit:**
- External API compatibility (Telegram, GitHub, Cloudflare send what they send)
- Input validation at system boundaries (user sends garbage, handle it)

---

## Part 1: Codification

The policy must be visible to every agent and human working on these repos. It goes in three places:

### 1.1 Create `CLAUDE.md` in colony repo root

```markdown
# Colony Repository

## Code Policy: No Legacy, No Fallback, No Backward Compatibility

These three rules are non-negotiable. They override all other considerations including "safety," "resilience," and "just in case."

**No legacy code.** When code is superseded, delete it in the same change. Git preserves history.

**No fallback logic.** One code path per operation. When it fails, fail loudly. Never silently degrade to an old path. Never write `try: new() except: old()`.

**No backward compatibility.** When you change a format, change ALL producers AND consumers in the same change. No normalizer maps, no version detection, no format converters. We control both sides of every interface.

What IS allowed:
- Handling missing data (file doesn't exist yet → return default)
- Error handling that fails loudly (raise, not swallow)
- External API format handling (Telegram/GitHub send what they send)

What is NOT allowed:
- Format sniffing: `if isinstance(data, list): ... else: data["master"]["tasks"]`
- Silent fallback: `try: taskcore_api() except: read_old_json_file()`
- Status normalizers: `{"in_progress": "in-progress"}` — pick one, change all callers
- Multi-path discovery: `for path in [new, old, legacy]: if path.exists()`
- Keeping dead code "for reference" — that's what git log is for
```

### 1.2 Create `CLAUDE.md` in taskcore repo root

Same policy text, adapted for taskcore context:

```markdown
# Taskcore Repository

## Code Policy: No Legacy, No Fallback, No Backward Compatibility

[Same text as colony, plus:]

Taskcore-specific applications:
- ONE persistence backend (JSONL). SQLite backend is archived.
- Bridge files (delegate-bridge.py, task-update-bridge.py, mcp-bridge.ts) are archived. The workspace scripts are canonical.
- Migration scripts (migrate.ts, migrate-to-jsonl.ts, reparent-migration.ts) are one-time and archived after use.
- The HTTP API is the ONLY interface. No direct file reads of taskcore state by external scripts.
```

### 1.3 Add to AGENTS.md (colony workspace)

Add a section near the top of AGENTS.md (after "First Run"):

```markdown
## Code Policy

Three rules. No exceptions.

1. **No legacy code** — delete superseded code in the same change
2. **No fallback logic** — one code path per operation, fail loudly
3. **No backward compatibility** — change all producers AND consumers together

See `docs/policy/no-legacy-code.md` for the full policy with examples.
```

### 1.4 Create standalone policy doc

Create `docs/policy/no-legacy-code.md` with the full policy text, edge case rulings, and examples. This is the canonical reference that CLAUDE.md and AGENTS.md point to.

---

## Part 2: Complete Violation Inventory

Every existing violation found across the codebase, organized by severity.

### TIER 1 — Actively Harmful (wrong behavior at runtime)

| # | Violation | Files | Type | Impact |
|---|-----------|-------|------|--------|
| 1 | `task_update.py` writes to archived `tasks.json` instead of taskcore API | `scripts/task_update.py:363-495` | Legacy code | Status updates silently lost |
| 2 | `_load_enriched_tasks()` falls back to taskmaster file when taskcore API fails | `scripts/task_state_export.py:1204-1225` | Fallback logic | Stale data served when taskcore slow |
| 3 | Dashboard queries taskmaster index for metadata enrichment | `scripts/dashboard/queries.py:271-353` | Fallback logic | Merges stale metadata into live data |
| 4 | Dashboard task finder falls back from taskmaster to taskcore state | `scripts/dashboard/queries.py:900-921` | Fallback logic | Searches dead file before live state |
| 5 | 5 systemd units reference deleted scripts | `infra/host/systemd/{whatsapp-personal-listener,dashboard-watchdog,gateway-degradation-watchdog,claude-telegram-bot,codex-telegram-bot}.service` | Legacy code | Would crash-loop if accidentally enabled |

### TIER 2 — Dead Weight (exists but serves no purpose)

| # | Violation | Files | Type | Impact |
|---|-----------|-------|------|--------|
| 6 | 3 unused bridge files in core/middle | `core/middle/{delegate-bridge.py,task-update-bridge.py,mcp-bridge.ts}` | Legacy code | Confusion, maintenance burden |
| 7 | 3 one-time migration scripts still in tree | `core/middle/{migrate.ts,reparent-migration.ts}`, `core/scripts/migrate-to-jsonl.ts` | Legacy code | Clutter |
| 8 | Legacy task picker reconciliation | `scripts/task_state_export.py:164-209` | Legacy code | Shadow comparison of dead selector |
| 9 | 12+ dead systemd units marked `expected: dead` in manifest | `infra/infrastructure-manifest.yaml:18-135` | Legacy code | Units + manifest entries for dead services |
| 10 | 7+ dead systemd unit files on disk | `infra/host/systemd/*.service` | Legacy code | Files reference deleted scripts |
| 11 | 14 dead tests testing archived scripts | `tests/test_announce_*.py`, `tests/test_cron_*.py`, etc. | Legacy code | Import errors if run |
| 12 | Dual-format tasks.json loaders (list vs nested) | `scripts/task_daily_summary.py:18-22`, `scripts/taskmaster_spawn_wrapper.py:45-52`, `scripts/dashboard/queries.py:355-362` | Backward compat | Support for format that no longer exists |
| 13 | `.taskmaster/` directory tree reference | AGENTS.md:26, docs/ops/task-dashboard.md:4 | Legacy code | Docs point to archived location |
| 14 | Root-level backward-compat symlinks | AGENTS.md:29 (`IDENTITY.md`, `MEMORY.md`, etc.) | Backward compat | 9+ symlinks exist solely for old paths |
| 15 | `model_health.json` fallback in dashboard-api.ts | `core/middle/dashboard-api.ts:1191-1193` | Fallback logic | Tries legacy file before building inline |
| 16 | Dashboard sidecar duplicates 5 Python dashboard endpoints | `core/middle/dashboard-api.ts` (all 1,552 LOC) | Legacy code | Entire server is redundant (see Item 9 plan) |
| 17 | Dead docs referencing `task-executor.mjs` | `docs/ops/recovery/failure-taxonomy.md`, `docs/ops/recovery/rollback-checklist.md`, `docs/design/orchestration-redesign.md` | Legacy code | Stale recovery procedures |
| 18 | SQLite persistence backend still in core | `core/core/index.ts:121-127`, `core/middle/config.ts:18-23` | Legacy code | Unused backend, JSONL is canonical |

### TIER 3 — Backward Compatibility (intentional but should be eliminated)

| # | Violation | Files | Type | Impact |
|---|-----------|-------|------|--------|
| 19 | Status normalizer maps (`in_progress` → `in-progress`) | `scripts/task_update.py:254`, `scripts/task_daily_summary.py:25-30`, `scripts/task_state_export.py:1618-1620`, `scripts/dashboard/queries.py:2483-2495`, `core/middle/task-update-bridge.py:23-32` | Backward compat | Two naming conventions coexist |
| 20 | `_map_status()` falls back to legacy `status` field | `scripts/dashboard/queries.py:2467-2495` | Backward compat | Old tasks still have `status` instead of `phase/condition` |
| 21 | Frontend handles two API response shapes for sessions | `apps/dashboard/src/api/dashboard.ts:190-229` | Backward compat | "Fallback for sidecars that only support list-by-agent shape" |
| 22 | Townhall bond schema legacy row canonicalization | `scripts/townhall_bond_schema.py:305-307`, `scripts/townhall_adapter.py:107-122` | Backward compat | Mixed v1/legacy data on disk |
| 23 | Multi-path session file resolution with 4+ fallbacks | `scripts/dashboard/queries.py:75-115` | Fallback logic | Nested fallback for CLI/API session files |
| 24 | Informed normalization duplicated 3x | `scripts/delegate.py`, `scripts/task_update.py`, `scripts/openclaw-mcp-server.mjs` | Legacy code | Same ~60 LOC reimplemented 3 times |
| 25 | Grocery wrapper marked "retrocompatível" | `scripts/grocery/pao-de-acucar-prices.js:3` | Backward compat | Wrapper around new implementation |

### TIER 4 — Acceptable (not violations of the policy)

These were flagged during the audit but do NOT violate the policy:

| Pattern | Why it's acceptable |
|---------|-------------------|
| `if not file.exists(): return default()` | Handling missing data, not old formats |
| `try: read_config() except FileNotFoundError: return {}` | Absent config is valid state |
| Dashboard state fallback (live → lastgood → memory cache) | Resilience for live serving, not backward compat |
| `try/catch` with error re-raise | Error handling, not fallback |
| Recovery guard version field | Clean schema evolution |
| RPC health monitor fallback roles | External infrastructure pattern, not code legacy |
| Townhall SX-compatible field normalization | External upstream format, not our legacy |

---

## Part 3: Remediation Plan

### Phase 1: Delete Dead Infrastructure (~30 min)

Delete systemd unit files for services that reference deleted scripts. Remove their manifest entries.

**Files to delete:**
```
infra/host/systemd/whatsapp-personal-listener.service
infra/host/systemd/dashboard-watchdog.service
infra/host/systemd/dashboard-watchdog.timer
infra/host/systemd/gateway-degradation-watchdog.service
infra/host/systemd/gateway-degradation-watchdog.timer
infra/host/systemd/claude-telegram-bot.service
infra/host/systemd/codex-telegram-bot.service
infra/host/systemd/housekeeping-instance.service
infra/host/systemd/housekeeping-instance.timer
infra/host/systemd/pnk-arb-bot.service
infra/host/systemd/snapshot-link-signer-dashboard.service
infra/host/systemd/openclaw-chromium.service
```

**Manifest update:** Remove all `expected: dead` entries from `infra/infrastructure-manifest.yaml`. The manifest should only contain services that are expected to be running.

**Live cleanup:**
```bash
# Disable and remove any lingering dead units
for unit in whatsapp-personal-listener dashboard-watchdog gateway-degradation-watchdog \
            claude-telegram-bot codex-telegram-bot housekeeping-instance pnk-arb-bot \
            snapshot-link-signer-dashboard openclaw-chromium; do
    systemctl --user disable "${unit}.service" 2>/dev/null
    systemctl --user disable "${unit}.timer" 2>/dev/null
done
# System-level dead units
sudo systemctl disable openclaw-task-executor.service 2>/dev/null
sudo systemctl disable openclaw-gateway.service 2>/dev/null
sudo systemctl disable caddy-api.service 2>/dev/null
sudo systemctl disable openclaw-dashboard.service 2>/dev/null
```

### Phase 2: Delete Dead Tests (~10 min)

Delete tests that import archived scripts.

**Files to delete** (all in `tests/`):
```
tests/test_announce_delivery_classifier.py
tests/test_cron_payload_lint.py
tests/test_cron_payload_lint_edge.py
tests/test_delivery_classifier_edge.py
tests/test_announce_bond.py
tests/test_announce_bond_edge.py
tests/test_announce_digest.py
tests/test_announce_incident.py
tests/test_announce_task.py
tests/test_announce_watchdog.py
tests/test_session_splitter.py
tests/test_announce_dispatcher.py
tests/test_task_router_ranking.py
tests/test_session_extraction_regression.py
```

These all import from scripts that no longer exist in `scripts/` (archived to `.archive/scripts/`).

### Phase 3: Fix task_update.py — Taskcore API Migration (~45 min)

This is the most critical fix. `task_update.py` currently reads/writes `.taskmaster/tasks/tasks.json` directly. Change it to call the taskcore HTTP API.

**What to do:**
1. Replace `_load_tasks()` / `_save_tasks()` with `_taskcore_post("/tasks/{id}/status", body)`
2. Replace `_load_tasks()` → `_taskcore_get("/tasks/{id}")` for reading current task state (needed for old_status and informed targets)
3. Remove `TASKS_JSON` constant, dual-format loader
4. Keep: CLI interface, review checklist validation (pre-flight), Telegram notifications, task log append
5. Extract shared informed normalization to `scripts/informed.py` (import in both `delegate.py` and `task_update.py`)

See `docs/design/bridge-consolidation-plan.md` for full details.

### Phase 4: Remove Taskmaster Fallbacks (~30 min)

**4a. `task_state_export.py:1204-1225`** — Remove the taskmaster fallback from `_load_enriched_tasks()`:
```python
# BEFORE: try taskcore, fallback to tasks.json
# AFTER: taskcore only, raise on failure
def _load_enriched_tasks() -> list[dict[str, Any]]:
    req = urllib.request.Request("http://127.0.0.1:18800/tasks", method="GET")
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        return data.get("tasks", [])
```

**4b. `task_state_export.py:164-209`** — Delete `read_shadow_reconciliation()` entirely. The legacy task picker no longer exists.

**4c. `dashboard/queries.py:271-353`** — Remove `_taskmaster_metadata_for_state()` and its call site. Taskcore state is the single source of truth.

**4d. `dashboard/queries.py:900-921`** — Remove the fallback search that tries taskmaster before taskcore state export. Query taskcore state only.

**4e. `dashboard/queries.py:355-362`** — Remove dual-format `_load_tasks()` (list vs nested). The function should only handle one format, or better, be replaced with a taskcore API call.

**4f. `task_daily_summary.py:18-22`** — Same dual-format loader. Replace with taskcore API call.

**4g. `taskmaster_spawn_wrapper.py`** — If this script still exists and reads tasks.json, archive it. It was part of the old executor.

### Phase 5: Eliminate Status Normalization Maps (~20 min)

Pick `in-progress` and `changes-requested` (hyphenated) as the ONLY canonical forms. Then:

1. Grep for `in_progress` and `changes_requested` (underscore form) across all files
2. Change every occurrence to the hyphenated form
3. Delete every normalizer map (`NORMALIZE = {"in_progress": "in-progress", ...}`)
4. Update `task_update.py` CLI to only accept hyphenated forms:
   ```python
   # BEFORE: choices=["pending", "in_progress", "in-progress", ...]
   # AFTER:  choices=["pending", "in-progress", "changes-requested", "review", "blocked", "done"]
   ```
5. Update AGENTS.md command examples to use hyphenated forms

**Risk:** If any data file on disk still contains `in_progress`, the reader will see an unknown status. The fix is to also update any live data files (taskcore events store statuses — check whether they use underscore form).

### Phase 6: Archive Bridge Files and Migration Scripts (~15 min)

In the `core/` repo:
```bash
mkdir -p .archive/middle-bridges .archive/migrations
git mv middle/delegate-bridge.py .archive/middle-bridges/
git mv middle/task-update-bridge.py .archive/middle-bridges/
git mv middle/mcp-bridge.ts .archive/middle-bridges/
git mv middle/migrate.ts .archive/migrations/
git mv middle/reparent-migration.ts .archive/migrations/
git mv scripts/migrate-to-jsonl.ts .archive/migrations/
```

Update `core/README.md` to remove references.

### Phase 7: Archive SQLite Persistence Backend (~20 min)

The JSONL backend is canonical. Archive the SQLite backend:

```bash
# In core/ repo
mkdir -p .archive/sqlite-backend
git mv core/sqlite-persistence.ts .archive/sqlite-backend/
git mv core/test/sqlite-persistence.test.ts .archive/sqlite-backend/
```

Remove the `persistenceBackend` config option. The constructor should only create `JsonlPersistence`. Remove the `dbPath` config field.

### Phase 8: Delete Root-Level Backward-Compat Symlinks (~10 min)

```bash
# In workspace root
rm -f IDENTITY.md MEMORY.md HEARTBEAT.md USER.md DELEGATION.md \
      TASKS.md TASK_LOG.md TOOLS.md 5WHY.md
# If memory/ is a symlink:
rm -f memory
```

Update AGENTS.md to remove the symlink documentation (line 29).

### Phase 9: Clean Up Dashboard-API.ts Fallback (~5 min, or deferred to Item 9)

In `core/middle/dashboard-api.ts:1191-1193`, remove the `model_health.json` fallback:

```typescript
// BEFORE: First try the legacy model_health.json file, then build inline
// AFTER:  Always build inline
function handleModels(): RouteResult {
    // Build model health data from OpenClaw config + gateway state
    // (remove the parseJSONFile(config.modelHealthFile) branch)
}
```

Or, if proceeding with the full sidecar consolidation (Item 9 plan), this gets deleted entirely.

### Phase 10: Clean Up Frontend Multi-Format Handling (~10 min)

In `apps/dashboard/src/api/dashboard.ts:190-229`, `getTaskSessions()` handles two response shapes:
```typescript
// Shape 1: { sessions: [...] }
// Shape 2 (fallback): { agents: [{ agentId, sessions }] }
```

Once the sidecar is consolidated into the Python dashboard (Item 9), pick ONE response shape and delete the other branch.

### Phase 11: Clean Up Documentation (~20 min)

**Delete or rewrite:**
- `docs/ops/recovery/failure-taxonomy.md` — references `task-executor.mjs` and old executor throughout
- `docs/ops/recovery/rollback-checklist.md` — references `task-executor.service`
- `docs/ops/task-dashboard.md:4` — references `.taskmaster/tasks/tasks.json`
- AGENTS.md:26 — directory tree still shows `.taskmaster/`
- AGENTS.md:29 — symlinks paragraph (after symlinks deleted in Phase 8)
- AGENTS.md:61-86 — update `task_update.py` examples to show taskcore-routed version

**Update:**
- AGENTS.md command examples to use hyphenated status names (after Phase 5)
- Any remaining references to `task-executor.mjs`, `task-executor.service`, `tasks.json`

### Phase 12: Townhall Bond Legacy Canonicalization (Deferred)

`townhall_bond_schema.py` and `townhall_adapter.py` have legacy row canonicalization. This is an external data format issue — legacy bond data exists on disk.

**Decision needed:** Run a one-time migration to canonicalize all legacy bond rows on disk, then delete the canonicalization code. Or, if the legacy data is no longer read, delete both the data and the code.

This is deferred because it requires understanding whether the legacy bond data is still queried.

---

## Part 4: Execution Order and Dependencies

```
Phase 1  (dead infra)           ─┐
Phase 2  (dead tests)           ─┤── Independent, can run in parallel
Phase 6  (archive bridges)      ─┤
Phase 8  (delete symlinks)      ─┘

Phase 3  (fix task_update.py)   ─┐── Depends on nothing, critical fix
Phase 5  (status normalization) ─┘── Should happen after Phase 3

Phase 4  (remove fallbacks)     ─── After Phase 3 (task_update.py must be fixed first)

Phase 7  (archive SQLite)       ─── Independent, core/ repo only

Phase 9  (dashboard-api.ts)     ─── After Phase 4, or standalone per Item 9 plan
Phase 10 (frontend cleanup)     ─── After Phase 9

Phase 11 (docs cleanup)         ─── After Phases 3-5 (docs must reflect new interfaces)

Phase 12 (townhall)             ─── Deferred, needs investigation
```

**Critical path:** Phase 3 (fix task_update.py) → Phase 4 (remove fallbacks) → Phase 5 (status normalization) → Phase 11 (docs). Everything else is independent.

---

## Part 5: Enforcement

### Automated (future)

A pre-commit hook or CI check that greps for banned patterns:

```bash
#!/bin/bash
# .git/hooks/pre-commit (or CI step)
BANNED_PATTERNS=(
    "fallback"        # in code comments
    "legacy"          # in code comments (excluding this policy doc)
    "backward.compat" # in code comments
    "in_progress"     # underscore status form
    "changes_requested" # underscore status form
    ".taskmaster/tasks/tasks.json"  # archived file path
    "task-executor"   # dead service
)
```

This is aspirational — the immediate enforcement is via CLAUDE.md instructions that agents read on every session.

### Manual (immediate)

During code review of any PR:
1. Check for new fallback paths: does any `except`/`catch` clause call alternative logic?
2. Check for format sniffing: does any function handle two data shapes?
3. Check for normalizer maps: does any dict convert between old and new names?
4. Check for new files that duplicate existing functionality

### Agent enforcement (immediate)

The CLAUDE.md instructions tell agents to actively refuse to write fallback code, even if asked to "add backward compatibility" or "support the old format." Agents should instead propose deleting the old format.

---

## Summary

| Phase | What | Files Changed | Time |
|-------|------|---------------|------|
| Codification | CLAUDE.md (×2), AGENTS.md, policy doc | 4 files created/edited | 15 min |
| Phase 1 | Delete 12 dead systemd units | 12 deleted, 1 edited | 30 min |
| Phase 2 | Delete 14 dead tests | 14 deleted | 10 min |
| Phase 3 | Fix task_update.py → taskcore API | 3 files edited | 45 min |
| Phase 4 | Remove taskmaster fallbacks | 3 files edited | 30 min |
| Phase 5 | Eliminate status normalizers | 6+ files edited | 20 min |
| Phase 6 | Archive bridges + migrations | 6 files moved | 15 min |
| Phase 7 | Archive SQLite backend | 2 files moved, 2 edited | 20 min |
| Phase 8 | Delete symlinks | 9 symlinks deleted, 1 file edited | 10 min |
| Phase 9 | Dashboard-api.ts consolidation | See Item 9 plan | 2 hours |
| Phase 10 | Frontend cleanup | 1 file edited | 10 min |
| Phase 11 | Documentation cleanup | 5+ files edited/deleted | 20 min |
| Phase 12 | Townhall bond (deferred) | TBD | TBD |
| **Total** | | **~75 files touched** | **~5.5 hours** |

### Violation Count

- **Tier 1 (actively harmful):** 5 violations → fixed in Phases 3-4
- **Tier 2 (dead weight):** 13 violations → fixed in Phases 1-2, 6-9
- **Tier 3 (backward compat):** 7 violations → fixed in Phases 5, 8, 10-12
- **Total:** 25 violations remediated, policy codified in 4 locations
