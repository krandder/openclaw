# Dashboard API Consolidation Plan

## Current State: Two Overlapping HTTP Servers

The dashboard is served by two independent HTTP servers running in parallel:

### 1. Python Dashboard Server (port 3000) — Primary

**File:** `scripts/dashboard/server.py` (954 LOC)
**Entry:** `scripts/task_dashboard_server.py`
**Service:** `task-dashboard.service`
**Access:** `ops.futarchy.ai` via Caddy → auth-gate → dashboard

Serves HTML pages, task management, state exports, memory APIs, session viewing (HTML), incident queries, model health, comms/Telegram data, search, and task mutations.

### 2. TypeScript Sidecar (port 18801) — Secondary

**File:** `core/middle/dashboard-api.ts` (1,552 LOC)
**Service:** `dashboard-api.service` (runs from `core/` working directory)
**Access:** `ops.futarchy.ai/api/dashboard/*` via Caddy → strip prefix → 18801

Serves structured JSON APIs: sessions (list + detail), incidents, model health, comms/Telegram, runtime state, user preferences, whoami.

### Frontend Consumer

**File:** `apps/dashboard/src/api/dashboard.ts` (262 LOC)
**Client:** `apps/dashboard/src/api/client.ts` — `dashboard` instance points to `/api/dashboard` (Caddy prefix, proxied to 18801)

The React frontend (`apps/dashboard/`) calls the sidecar exclusively for: sessions, runtime, incidents, incident stats, model health, comms, user prefs.

## Endpoint Overlap

| Capability | Python Dashboard | TS Sidecar | Overlap? |
|------------|-----------------|------------|----------|
| Health check | `GET /api/healthz` | `GET /health` | **Duplicate** |
| Incidents query | `GET /api/incidents` | `GET /incidents` | **Duplicate** (same DB, same filters) |
| Incident stats | `GET /api/incidents/stats` | `GET /incidents/stats` | **Duplicate** (same DB, same logic) |
| Model health | `GET /api/models` | `GET /models` | **Partial** (Python has more: archetypes, skip list) |
| Comms/Telegram | `GET /api/comms` | `GET /comms` | **Duplicate** (same files, same structure) |
| Session list | — | `GET /sessions` | **Sidecar only** |
| Session detail | `GET /api/session/tail` (HTML-oriented) | `GET /sessions/:agent/:id` | **Different** (Python=HTML, TS=JSON) |
| Runtime state | — | `GET /runtime` | **Sidecar only** |
| User prefs | — | `GET/PUT /prefs` | **Sidecar only** |
| User identity | — | `GET /whoami` | **Sidecar only** |
| Task state/export | `GET /api/state.json`, `/api/export` | — | **Python only** |
| Task mutations | `POST /api/task/:id/status`, etc. | — | **Python only** |
| Search | `GET /api/search` | — | **Python only** |
| Memory | `GET /api/memory/*` | — | **Python only** |
| HTML pages | All page routes | — | **Python only** |

**5 endpoints are duplicated.** The sidecar adds 4 unique JSON endpoints (sessions, runtime, prefs, whoami).

## Why This is a Problem

1. **Two processes to maintain**: Two services, two systemd units, two sets of dependencies (Python + Node/tsx), two things to monitor.
2. **Duplicated logic**: Incident queries, comms data loading, model health — implemented twice in different languages with potential for drift.
3. **Confusing routing**: Caddy routes `/api/dashboard/*` to sidecar, everything else to Python dashboard. A single URL typo sends traffic to the wrong server.
4. **Dependency weight**: The sidecar pulls in `tsx` (TypeScript runtime), `better-sqlite3` (native module), and runs from the `core/` nested repo. The Python dashboard already has SQLite access via stdlib.
5. **Fragile deployment**: The sidecar requires `core/` to be compiled. If the taskcore nested repo has issues, the sidecar dies but the Python dashboard keeps running — leading to partial failures.

## Solution: Move Unique Sidecar Endpoints into Python Dashboard

Migrate the 4 unique capabilities (sessions JSON, runtime, prefs, whoami) into the Python dashboard server, then retire the sidecar.

### What Moves to Python

| Endpoint | Sidecar LOC | Migration Complexity | Notes |
|----------|-------------|---------------------|-------|
| `GET /sessions` (list) | ~120 | Medium | Reads JSONL session files, lists by agent |
| `GET /sessions/:agent/:id` (detail) | ~90 | Medium | Parses JSONL session file, extracts messages |
| `GET /runtime` | ~15 | Trivial | Reads `data/task-dashboard/taskcore-state.json` |
| `GET /whoami` | ~3 | Trivial | Returns username from `X-Auth-User` header |
| `GET/PUT /prefs` | ~40 | Low | Read/write `data/dashboard-prefs/{user}.json` |

Total: ~270 LOC of logic. The remaining ~1,280 LOC in the sidecar is duplicated functionality (incidents, comms, models, gateway log parsing) or boilerplate (HTTP server, caching, helpers).

### What Stays in Python (already there)

Incidents, incident stats, comms, model health — the Python dashboard already serves all of these. The sidecar's versions are redundant.

### What Gets Deleted

The entire `core/middle/dashboard-api.ts` file (1,552 LOC), the `dashboard-api.service` systemd unit, and the Caddy `/api/dashboard/*` route.

## Implementation Steps

### Step 1: Add session endpoints to Python dashboard

Create `scripts/dashboard/sessions.py` (~150 LOC) with:

```python
def list_sessions(sessions_dir: Path, workspace_sessions_dir: Path, agent_id: str | None = None) -> dict:
    """List all agent sessions from JSONL session directories."""
    # Walk agent subdirectories in both dirs
    # For each agent, list session files with size/mtime
    # Return { agents: [{ agentId, sessionCount, sessions: [...] }] }

def parse_session_file(file_path: Path, agent_id: str, session_id: str, offset: int, limit: int) -> dict:
    """Parse a JSONL session file and extract messages."""
    # Read lines, parse JSON objects
    # Extract role, content, tool calls, usage
    # Return { sessionId, agentId, startedAt, messageCount, messages: [...] }
```

The session file format is Claude Code's JSONL format. The sidecar already parses it (lines 480-572 of dashboard-api.ts). The Python version is a straightforward port.

**Session directories to scan:**
- `~/.claude/projects/` — global Claude Code sessions
- Workspace-specific sessions (per-agent subdirectories)

Both paths are already known to the Python dashboard config (`SESSIONS_DIR`, `WORKSPACE_SESSIONS_DIR` — add to `config.py`).

### Step 2: Add runtime, prefs, whoami endpoints

Add to `scripts/dashboard/server.py` do_GET handler:

```python
# GET /api/runtime — read taskcore runtime state
if path == "/api/runtime":
    runtime_file = ROOT / "data" / "task-dashboard" / "taskcore-state.json"
    data = json.loads(runtime_file.read_text()) if runtime_file.exists() else {"activeRuns": []}
    return self._json_response(data)

# GET /api/whoami — return authenticated user
if path == "/api/whoami":
    user = self.headers.get("X-Auth-User", "")
    return self._json_response({"user": user or None})

# GET /api/prefs — read user preferences
if path == "/api/prefs":
    user = self.headers.get("X-Auth-User", "")
    prefs_file = ROOT / "data" / "dashboard-prefs" / f"{user}.json"
    data = json.loads(prefs_file.read_text()) if prefs_file.exists() else {}
    return self._json_response(data)
```

Add to do_PUT or do_POST:

```python
# PUT /api/prefs — save user preferences
if path == "/api/prefs":
    user = self.headers.get("X-Auth-User", "")
    body = json.loads(self._read_body())
    prefs_dir = ROOT / "data" / "dashboard-prefs"
    prefs_dir.mkdir(parents=True, exist_ok=True)
    (prefs_dir / f"{user}.json").write_text(json.dumps(body, indent=2))
    return self._json_response({"ok": True})
```

### Step 3: Update Caddy routing

Remove the `/api/dashboard/*` route from the Caddyfile. All traffic goes to the Python dashboard.

**Before:**
```
handle /api/taskcore/* {
    uri strip_prefix /api/taskcore
    reverse_proxy 127.0.0.1:18800
}

handle /api/dashboard/* {
    uri strip_prefix /api/dashboard
    reverse_proxy 127.0.0.1:18801
}
```

**After:**
```
handle /api/taskcore/* {
    uri strip_prefix /api/taskcore
    reverse_proxy 127.0.0.1:18800
}

# /api/dashboard/* route removed — all dashboard API served by Python dashboard
```

### Step 4: Update frontend API client

In `apps/dashboard/src/api/client.ts`, change the `dashboard` base URL from `/api/dashboard` to the Python dashboard's API path (likely the same origin, just different path prefix).

The endpoint paths themselves match — the sidecar uses `/sessions`, `/runtime`, `/incidents` etc. The Python dashboard uses `/api/sessions`, `/api/runtime`, `/api/incidents`. So the client needs to update from:

```typescript
// Before: dashboard client → /api/dashboard/sessions → Caddy → 18801/sessions
// After:  dashboard client → /api/sessions → Caddy → 3000/api/sessions
```

This means changing `dashboard.baseURL` from `/api/dashboard` to `/api` in the client config, OR adding the `/api` prefix in each function call.

**Files to update:**
- `apps/dashboard/src/api/client.ts` — change base URL
- `apps/dashboard/vite.config.ts` — update proxy config for dev mode

### Step 5: Stop and disable sidecar

```bash
systemctl --user stop dashboard-api.service
systemctl --user disable dashboard-api.service
```

### Step 6: Clean up

- Remove `infra/host/systemd/dashboard-api.service`
- Remove sidecar reference from `infra/infrastructure-manifest.yaml`
- Remove sidecar from `infra/host/setup.sh` and `infra/host/bootstrap.sh` service lists
- Remove sidecar health check from `infra/host/validate-colony.sh`
- Remove sidecar restart from `infra/host/workspace-merge-main.sh`
- The `core/middle/dashboard-api.ts` file lives in the `core/` nested repo — it can be archived there separately

### Step 7: Verify

| Page | What to verify |
|------|---------------|
| Sessions page | Lists agents and sessions, detail view works |
| Live page | Runtime data (active runs) loads |
| Overview page | Incidents, model health, runtime all load |
| Comms page | Telegram directory, allowlist, pairing data loads |
| Incidents page | Query filters work, stats panel works |
| User prefs | Theme toggle persists across page loads |

## What This Does NOT Change

- Python dashboard server (port 3000) — stays as-is, gains 4 new endpoints
- Taskcore daemon HTTP API (port 18800) — unaffected
- Auth-gate (port 3100) — unaffected
- Incident data flow (JSONL → ingest → SQLite → query) — unaffected
- Session file format — read-only, no changes
- Frontend app structure — only client base URL changes

## Migration Path for the Gateway Log Parsing

The sidecar has a `parseGatewayLogMetrics()` function (lines 1053-1188) that parses `/tmp/openclaw/openclaw-*.log` to extract provider success/failure rates. The Python dashboard's `GET /api/models` does not have this.

**Options:**
- **A. Port to Python**: Add gateway log parsing to the Python model health handler. ~130 LOC of log parsing logic.
- **B. Skip it**: The gateway log metrics are "nice to have" — they show success rates in the model health panel. If the panel works without them (shows provider config + auth status only), skip the log parsing for now and add it later if needed.
- **C. Separate script**: Create a small cron script that writes `data/model-metrics.json` from gateway logs. Both dashboard and any future consumer read the cached file.

**Recommendation:** Option B initially. The Python dashboard's `/api/models` already shows archetypes, providers, and skip list. Gateway log success rates can be added in a follow-up.

## Risk

**Low.** The migration is additive — new endpoints are added to the Python dashboard before the sidecar is removed. The only breaking change is the frontend client URL update, which can be tested in dev mode first.

**Rollback:** Re-enable `dashboard-api.service` and revert Caddy config. The sidecar code doesn't change until cleanup.

**Data loss risk:** Zero. All data is read from files/SQLite. No writes change format.

## Estimated Effort

| Step | Effort |
|------|--------|
| Session endpoints (Python) | 45 min |
| Runtime + prefs + whoami endpoints | 15 min |
| Caddy routing update | 5 min |
| Frontend client URL update | 10 min |
| Stop/disable sidecar | 2 min |
| Clean up references | 15 min |
| Verify all pages | 15 min |
| **Total** | **~2 hours** |

## Appendix: Architecture Before and After

### Before (two servers)

```
Browser → Caddy (ops.futarchy.ai)
    ├── /api/dashboard/* → strip prefix → 127.0.0.1:18801 (TS sidecar)
    │     ├── /sessions
    │     ├── /sessions/:agent/:id
    │     ├── /incidents          ← DUPLICATE
    │     ├── /incidents/stats    ← DUPLICATE
    │     ├── /models             ← DUPLICATE
    │     ├── /comms              ← DUPLICATE
    │     ├── /runtime
    │     ├── /prefs
    │     └── /whoami
    │
    └── /* → auth-gate (3100) → 127.0.0.1:3000 (Python dashboard)
          ├── /api/healthz
          ├── /api/incidents      ← DUPLICATE
          ├── /api/incidents/stats ← DUPLICATE
          ├── /api/models         ← DUPLICATE
          ├── /api/comms          ← DUPLICATE
          ├── /api/state.json
          ├── /api/export
          ├── /api/search
          ├── /api/memory/*
          ├── /api/task/:id/status (POST)
          └── HTML pages
```

### After (single server)

```
Browser → Caddy (ops.futarchy.ai)
    └── /* → auth-gate (3100) → 127.0.0.1:3000 (Python dashboard)
          ├── /api/healthz
          ├── /api/sessions           ← NEW (from sidecar)
          ├── /api/sessions/:agent/:id ← NEW (from sidecar)
          ├── /api/incidents
          ├── /api/incidents/stats
          ├── /api/models
          ├── /api/comms
          ├── /api/runtime            ← NEW (from sidecar)
          ├── /api/prefs              ← NEW (from sidecar)
          ├── /api/whoami             ← NEW (from sidecar)
          ├── /api/state.json
          ├── /api/export
          ├── /api/search
          ├── /api/memory/*
          ├── /api/task/:id/status (POST)
          └── HTML pages
```

One server. One service. One language. No duplication.
