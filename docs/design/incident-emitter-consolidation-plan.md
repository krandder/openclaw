# Incident Emitter Consolidation Plan

## Current State: Four Independent Implementations

The incident contract (append a structured JSON record to a daily JSONL file) is implemented independently in four places:

### 1. `scripts/incident.py` (Python, 216 LOC) — Full featured

Features: dedup (5-min window, last 20 lines), Telegram notification (warning/error/critical), O_APPEND atomic write, library import + CLI mode.

19 categories, 4 severities.

**Live callers:**
| Caller | How |
|--------|-----|
| `scripts/recovery_audit_sink.py` | subprocess CLI |
| `scripts/session_delivery_guard.py` | subprocess CLI |
| `scripts/infra_drift_reconciler.py` | `from incident import append_incident` (library) |
| `infra/host/crontab-drift-check.sh` | subprocess CLI |

### 2. `scripts/incident.mjs` (Node, 159 LOC) — Full featured

Features: dedup (5-min window, last 20 lines), Telegram notification, O_APPEND atomic write, library export only (no CLI).

Same 19 categories, same 4 severities. Exact same logic as Python, re-implemented in JavaScript.

**Live callers:**
| Caller | How |
|--------|-----|
| `scripts/openclaw-mcp-server.mjs` | `import { appendIncident }` (library) |
| `scripts/task-executor.mjs` | `import { appendIncident }` (**DEAD** — executor is stopped) |

### 3. `scripts/incident.sh` (Bash, 56 LOC) — Minimal

Features: JSON build with printf, append to JSONL. **No dedup, no Telegram notification.**

**Live callers:**
| Caller | How |
|--------|-----|
| `scripts/watchdog.sh` | `source scripts/incident.sh` |
| `infra/host/workspace-merge-main.sh` | `source scripts/incident.sh` |

### 4. `core/middle/dispatcher.ts` (TypeScript, 46 LOC inline) — Minimal

Features: JSON build, `fs.appendFileSync`. **No dedup, no Telegram notification.** Only 7 categories (subset).

**Live callers:**
| Caller | How |
|--------|-----|
| `core/middle/dispatcher.ts` | inline function in same file |

## What Can Diverge

Since the implementations are independent, any of these can silently diverge:

| Attribute | incident.py | incident.mjs | incident.sh | dispatcher.ts |
|-----------|-------------|--------------|-------------|---------------|
| Categories | 19 | 19 (same) | unchecked | 7 (subset) |
| Severities | 4 | 4 (same) | unchecked | 4 (same) |
| Dedup | 5min/20 lines | 5min/20 lines | none | none |
| Telegram notify | yes | yes | no | no |
| ID format | `inc_YYYYMMDD_HHMMSS_xxxxx` | same | same | same |
| Record schema | 15 fields | 15 fields (same) | 15 fields (same) | 15 fields (same) |
| Atomic write | O_APPEND | O_APPEND | `>>` redirect | appendFileSync |
| Fallback severity | "info" | "info" | none | n/a (typed) |
| Fallback category | "unexpected-behavior" | "unexpected-behavior" | none | n/a (typed) |

Today they're in sync. But adding a category to `incident.py` (e.g., `"session-overflow"`) means you must also add it to `incident.mjs` and `dispatcher.ts`. There's no mechanism enforcing this.

## Solution: Canonical Schema File + Python as Primary

### Part 1: Create shared schema file

`data/schemas/incident-schema.json` — single source of truth for the incident contract:

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "description": "Incident record schema — single source of truth for all emitters",
  "version": 1,

  "severities": ["critical", "error", "warning", "info"],

  "categories": [
    "agent-crash", "agent-timeout", "agent-error", "tool-failure",
    "task-blocked", "retry-exhausted", "rate-limit", "context-overflow",
    "deploy-failure", "health-check-fail", "connectivity", "pairing-failure",
    "data-inconsistency", "performance", "security", "config-error",
    "resource-exhaustion", "delivery-failure", "unexpected-behavior"
  ],

  "record": {
    "required": ["id", "ts", "severity", "category", "source", "summary"],
    "properties": {
      "id": { "type": "string", "pattern": "^inc_\\d{8}_\\d{6}_[a-z0-9]{5}$" },
      "ts": { "type": "string", "format": "date-time" },
      "severity": { "type": "string", "enum": ["critical", "error", "warning", "info"] },
      "category": { "type": "string" },
      "source": { "type": "string" },
      "detection": { "type": "string", "default": "auto" },
      "summary": { "type": "string" },
      "detail": { "type": ["string", "null"] },
      "context": { "type": ["object", "null"] },
      "chain_id": { "type": ["string", "null"] },
      "parent_id": { "type": ["string", "null"] },
      "tags": { "type": "array", "items": { "type": "string" } },
      "resolved": { "type": "boolean" },
      "resolved_at": { "type": ["string", "null"] },
      "resolved_by": { "type": ["string", "null"] }
    }
  },

  "dedup": {
    "windowSeconds": 300,
    "tailLines": 20,
    "matchFields": ["source", "category", "summary"]
  },

  "telegram": {
    "notifySeverities": ["warning", "error", "critical"],
    "defaultTarget": "-5270769777"
  }
}
```

This file is the contract. To add a category, you add it here. All implementations read from this file.

### Part 2: Update incident.py to load from schema

```python
# At module load time:
_SCHEMA_PATH = WORKSPACE / "data" / "schemas" / "incident-schema.json"

def _load_schema():
    if _SCHEMA_PATH.exists():
        schema = json.loads(_SCHEMA_PATH.read_text())
        return set(schema["severities"]), set(schema["categories"])
    # Fallback to hardcoded (for standalone use outside workspace)
    return VALID_SEVERITIES, VALID_CATEGORIES

VALID_SEVERITIES, VALID_CATEGORIES = _load_schema()
```

The hardcoded sets become fallback only. The schema file is the source of truth.

### Part 3: Replace incident.mjs with a thin CLI wrapper

The only live Node caller is `openclaw-mcp-server.mjs`. Replace the `import { appendIncident }` with a subprocess call to `incident.py`:

```javascript
// Before (incident.mjs import):
import { appendIncident } from "./incident.mjs";
appendIncident({ severity: "error", category: "agent-crash", summary: "..." });

// After (subprocess call to incident.py):
import { execFileSync } from "node:child_process";

function appendIncident({ severity, category, summary, source, detail, context }) {
  try {
    const args = [
      "scripts/incident.py",
      "--severity", severity,
      "--category", category,
      "--summary", summary,
    ];
    if (source) args.push("--source", source);
    if (detail) args.push("--detail", detail);
    if (context) args.push("--context-json", JSON.stringify(context));

    const result = execFileSync("python3", args, {
      cwd: process.env.OPENCLAW_STATE_DIR || `${process.env.HOME}/.openclaw/workspace`,
      timeout: 10_000,
      encoding: "utf-8",
      stdio: ["ignore", "pipe", "pipe"],
    });
    return result.trim() || null;
  } catch {
    return null;
  }
}
```

**Trade-off**: ~50ms latency per incident (Python startup). Incidents are rare events (a few per hour at most), so this is negligible. The benefit is one implementation, one dedup logic, one Telegram path.

**Alternative** (lower latency, more code): Keep `incident.mjs` but have it read categories/severities from the schema file instead of hardcoding them:

```javascript
const schema = JSON.parse(readFileSync(join(WORKSPACE, "data/schemas/incident-schema.json"), "utf-8"));
const VALID_SEVERITIES = new Set(schema.severities);
const VALID_CATEGORIES = new Set(schema.categories);
```

This keeps the Node-native dedup and Telegram logic but ensures categories/severities are always in sync. The dedup logic would still be duplicated, but the most common source of drift (category lists) is eliminated.

**Recommendation**: Use the subprocess approach. It eliminates duplication completely. The MCP server calls `appendIncident` in exactly 2 places (the `report_incident` MCP tool handler). 50ms latency is invisible.

### Part 4: Update incident.sh to load categories from schema

The Bash emitter has no category validation at all. Add a lightweight check:

```bash
# At source time, load categories from schema if jq is available:
if command -v jq &>/dev/null && [[ -f "${INCIDENT_WORKSPACE}/data/schemas/incident-schema.json" ]]; then
    _VALID_CATEGORIES=$(jq -r '.categories[]' "${INCIDENT_WORKSPACE}/data/schemas/incident-schema.json" | tr '\n' '|')
fi

report_incident() {
    local severity="$1"
    local category="$2"
    # ... existing logic ...

    # Optional: warn on unknown category (don't block — bash callers are often in error paths)
    if [[ -n "$_VALID_CATEGORIES" ]] && ! echo "$category" | grep -qE "^(${_VALID_CATEGORIES%|})$"; then
        echo "[incident.sh] WARNING: unknown category '$category'" >&2
    fi
    # ... continue with append ...
}
```

This is best-effort validation — doesn't block the write (incidents from error paths must never fail), but logs a warning for unknown categories.

### Part 5: Update dispatcher.ts to use schema or incident.py

The dispatcher has an inline `appendIncident` with only 7 categories. Two options:

**Option A** (recommended if dispatcher is being disabled): Do nothing. The dispatcher is being disabled in the autonomous agent cutover. The inline function will stop being called. Remove it when the dispatcher code is cleaned up.

**Option B** (if dispatcher stays): Replace the inline function with a subprocess call to `incident.py`, same pattern as the MCP server. Or read the schema file for category validation.

**Recommendation**: Option A. The dispatcher is being disabled per the taskcore evolution plan. Don't invest in fixing a dead code path.

## Implementation Steps

### Step 1: Create schema file

```bash
mkdir -p data/schemas
```

Write `data/schemas/incident-schema.json` with the canonical categories, severities, record shape, dedup config, and Telegram config.

### Step 2: Update incident.py to load from schema

Add `_load_schema()` function. Keep hardcoded sets as fallback for when the schema file doesn't exist (e.g., running incident.py standalone outside the workspace).

Verify: `python3 scripts/incident.py --severity error --category agent-crash --summary "test"` produces same output.

### Step 3: Replace incident.mjs usage in openclaw-mcp-server.mjs

In `scripts/openclaw-mcp-server.mjs`:
- Remove `import { appendIncident } from "./incident.mjs";` (line 14)
- Add inline `appendIncident()` function that shells out to `python3 scripts/incident.py`
- Update the 1 call site (line 707) — the function signature stays the same

Verify: MCP `report_incident` tool still works.

### Step 4: Delete incident.mjs

```bash
git rm scripts/incident.mjs
```

The only remaining reference will be in `task-executor.mjs` which is dead code (executor is stopped, will be archived separately).

### Step 5: Update incident.sh to validate against schema (optional)

Add the `jq`-based category check. This is low priority — the Bash emitter is used by watchdog and merge-main, which always pass valid categories.

### Step 6: Add gitignore entry for schema (not needed — schema should be tracked)

The schema file IS the contract. It must be version-controlled. No gitignore changes.

### Step 7: Verify all callers

| Caller | Verification |
|--------|-------------|
| `recovery_audit_sink.py` | `python3 scripts/recovery_audit_sink.py --help` still works |
| `session_delivery_guard.py` | cron runs without error |
| `infra_drift_reconciler.py` | `python3 scripts/infra_drift_reconciler.py --dry-run` works |
| `crontab-drift-check.sh` | runs without error |
| `openclaw-mcp-server.mjs` | MCP `report_incident` tool returns incident ID |
| `watchdog.sh` | `bash scripts/watchdog.sh --dry-run` works |
| `workspace-merge-main.sh` | merge timer runs without error |

## What This Does NOT Change

- JSONL file format (same record schema, same daily files)
- Incident ID format (`inc_YYYYMMDD_HHMMSS_xxxxx`)
- Dedup behavior (5-min window, match on source+category+summary)
- Telegram notification behavior (warning/error/critical to Status Updates group)
- `incident_ingest.py` (reads JSONL → SQLite, doesn't care who wrote it)
- Dashboard incident queries (reads from incidents.db)
- `incident.sh` interface (`source` + `report_incident` function)
- `incident.py` CLI interface (all arguments identical)

## Migration Path for Adding New Categories

**Before** (today): Edit `incident.py` line 29, `incident.mjs` line 17, hope you remember `dispatcher.ts` line 43.

**After**: Edit `data/schemas/incident-schema.json` one place. All emitters pick it up.

## Risk

Low. The only behavioral change is `openclaw-mcp-server.mjs` switching from in-process `appendIncident` to subprocess `python3 incident.py`. This adds ~50ms latency but gains dedup (which the MCP server currently gets via `incident.mjs` anyway).

If Python is somehow unavailable, the subprocess call fails silently (returns null). Incidents are best-effort — the MCP tool's primary function (report_incident) already handles null returns.

## Estimated Effort

| Step | Effort |
|------|--------|
| Create schema file | 10 min |
| Update incident.py to load schema | 10 min |
| Replace incident.mjs in MCP server | 15 min |
| Delete incident.mjs | 1 min |
| Update incident.sh (optional) | 10 min |
| Verify all callers | 10 min |
| **Total** | **~1 hour** |

## Appendix: Full Caller Map

```
                    ┌─────────────────────────────────┐
                    │  data/schemas/incident-schema.json │
                    │  (canonical categories/severities) │
                    └──────────┬──────────────────────┘
                               │ reads
                    ┌──────────▼──────────┐
                    │   scripts/incident.py │  ← PRIMARY emitter
                    │   (dedup + Telegram)  │
                    └──┬──────┬──────┬────┘
                       │      │      │
          ┌────────────┤      │      ├──────────────┐
          │ subprocess  │ import│      │ subprocess   │
          ▼            ▼      ▼      ▼              ▼
  recovery_    infra_drift_  session_    crontab-    openclaw-mcp-
  audit_sink   reconciler   delivery    drift-      server.mjs
  .py          .py          guard.py    check.sh    (NEW: subprocess)

                    ┌──────────────────────┐
                    │  scripts/incident.sh   │  ← BASH emitter (minimal)
                    │  (no dedup, no notify) │
                    └──┬──────────────┬────┘
                       │ source       │ source
                       ▼              ▼
                  watchdog.sh    workspace-
                                merge-main.sh

                    ┌──────────────────────────┐
                    │ dispatcher.ts (inline)     │  ← BEING DISABLED
                    │ (no dedup, no notify)       │
                    │ 7/19 categories             │
                    └────────────────────────────┘
```
