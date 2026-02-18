#!/usr/bin/env python3
"""Taskmaster dashboard (read/write).

Security model:
- Binds to Tailscale IP only (DASH_BIND).
- Write operations require a shared token via header: X-Auth-Token == DASH_TOKEN.

This intentionally keeps scope small: status changes + append-only notes.
"""

from __future__ import annotations

import ipaddress
import json
import os
import re
import socket
import time
import subprocess
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse
from collections import deque

ROOT = Path("/home/ubuntu/.openclaw/workspace")
EXPORTER = ROOT / "scripts/task_state_export.py"
STATE = ROOT / "data/task-dashboard/state.json"
STATE_LASTGOOD = ROOT / "data/task-dashboard/state.lastgood.json"
TASKMASTER = ROOT / ".taskmaster/tasks/tasks.json"
TASK_LOG = ROOT / "TASK_LOG.md"
EVENTS = ROOT / "data/task-dashboard/events.jsonl"
TASK_META = ROOT / "data/task-dashboard/task_meta.json"
SESS_TAGS = ROOT / "data/sessions/tags.json"
SYNC = ROOT / "scripts/taskmaster_sync.py"
APP_JS = ROOT / "scripts/task_dashboard_app.js"
STARTUP_HEALTH = ROOT / "data/task-dashboard/startup_health.json"

ALLOWED_STATUS = {"pending", "in-progress", "blocked", "stuck", "done"}

_EXPORT_LOCK = threading.Lock()
_LAST_EXPORT_TS = 0.0
_LAST_STATE_BYTES: bytes | None = None
_LAST_STATE_TS = 0.0
_DEFAULT_API_BUDGET_MS = 250


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def utcnow_ms() -> int:
    return int(time.time() * 1000)


def load_task_meta() -> dict[str, Any]:
    if not TASK_META.exists():
        return {}
    try:
        obj = json.loads(TASK_META.read_text(encoding="utf-8"))
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def save_task_meta(obj: dict[str, Any]) -> None:
    TASK_META.parent.mkdir(parents=True, exist_ok=True)
    tmp = TASK_META.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(TASK_META)


def load_session_tags() -> dict[str, Any]:
    if not SESS_TAGS.exists():
        return {}
    try:
        obj = json.loads(SESS_TAGS.read_text(encoding="utf-8"))
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def save_session_tags(obj: dict[str, Any]) -> None:
    SESS_TAGS.parent.mkdir(parents=True, exist_ok=True)
    tmp = SESS_TAGS.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(SESS_TAGS)


def run_export() -> None:
    """Best-effort exporter with timeout/backpressure.

    Avoid hanging request handlers when exporter stalls.
    """
    global _LAST_EXPORT_TS
    now = time.time()
    # If we have a recent snapshot, avoid re-export storm.
    if STATE.exists() and (now - _LAST_EXPORT_TS) < 2.0:
        return
    if not _EXPORT_LOCK.acquire(blocking=False):
        return
    try:
        subprocess.run(["python3", str(EXPORTER)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=8, check=False)
        _LAST_EXPORT_TS = time.time()
    except subprocess.TimeoutExpired:
        # Keep serving last known state instead of blocking.
        pass
    finally:
        _EXPORT_LOCK.release()


def _read_state_snapshot() -> tuple[bytes | None, bool, str | None]:
    """Return state bytes, degraded flag, and fallback reason."""
    global _LAST_STATE_BYTES, _LAST_STATE_TS
    try:
        data = STATE.read_bytes()
        if data:
            _LAST_STATE_BYTES = data
            _LAST_STATE_TS = time.time()
            return data, False, None
    except Exception:
        pass

    # First fallback: durable last-good snapshot maintained by exporter.
    try:
        data = STATE_LASTGOOD.read_bytes()
        if data:
            _LAST_STATE_BYTES = data
            _LAST_STATE_TS = time.time()
            return data, True, "state_lastgood"
    except Exception:
        pass

    # Second fallback: in-memory cache from prior successful reads.
    if _LAST_STATE_BYTES:
        return _LAST_STATE_BYTES, True, "memory_cache"
    return None, False, "state_missing"


def _state_meta(degraded: bool, fallback_reason: str | None, started_ts: float | None = None) -> dict[str, Any]:
    now = time.time()
    age = max(0.0, now - _LAST_STATE_TS) if _LAST_STATE_TS else None
    budget_ms = int(os.environ.get("DASH_API_BUDGET_MS", str(_DEFAULT_API_BUDGET_MS)) or _DEFAULT_API_BUDGET_MS)
    elapsed_ms = int((now - started_ts) * 1000) if started_ts else 0
    return {
        "freshnessAgeSec": round(age, 3) if age is not None else None,
        "degraded": bool(degraded),
        "fallbackReason": fallback_reason,
        "responseBudgetMs": budget_ms,
        "responseElapsedMs": elapsed_ms,
        "responseCeilingBreached": elapsed_ms > budget_ms if started_ts else False,
    }


def _inject_state_meta(data: bytes, meta: dict[str, Any]) -> bytes:
    try:
        obj = json.loads(data.decode("utf-8"))
        if isinstance(obj, dict):
            # Keep structured metadata under _meta while also exposing the
            # three degraded-schema compatibility fields at top level.
            obj["_meta"] = meta
            for k in ("freshnessAgeSec", "degraded", "fallbackReason"):
                obj[k] = meta.get(k)
            return (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")
    except Exception:
        pass
    return data


def run_sync() -> None:
    os.system(f"python3 {SYNC} >/dev/null 2>&1")


def backup_file(path: Path) -> Path:
    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    bak = path.with_suffix(path.suffix + f".bak.{ts}")
    bak.write_bytes(path.read_bytes())
    return bak


def load_tasks() -> dict[str, Any]:
    return json.loads(TASKMASTER.read_text(encoding="utf-8"))


def save_tasks(obj: dict[str, Any]) -> None:
    tmp = TASKMASTER.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(TASKMASTER)


def append_task_log(line: str) -> None:
    TASK_LOG.parent.mkdir(parents=True, exist_ok=True)
    with TASK_LOG.open("a", encoding="utf-8") as f:
        f.write(line.rstrip("\n") + "\n")


def append_event(evt: dict[str, Any]) -> None:
    EVENTS.parent.mkdir(parents=True, exist_ok=True)
    with EVENTS.open("a", encoding="utf-8") as f:
        f.write(json.dumps(evt, ensure_ascii=False) + "\n")


def find_task(obj: dict[str, Any], task_id: int) -> dict[str, Any] | None:
    for t in obj.get("master", {}).get("tasks", []):
        if int(t.get("id")) == int(task_id):
            return t
    return None


def _norm_q(q: str) -> str:
    return re.sub(r"\s+", " ", (q or "").strip())


def _match(text: str, q: str) -> bool:
    if not q:
        return False
    return q.lower() in (text or "").lower()


def _tail_lines(path: Path, max_lines: int = 1200) -> list[str]:
    try:
        dq: deque[str] = deque(maxlen=max_lines)
        with path.open("r", encoding="utf-8", errors="replace") as f:
            for ln in f:
                dq.append(ln.rstrip("\n"))
        return list(dq)
    except Exception:
        return []


def global_search(q: str, limit: int = 30) -> dict[str, Any]:
    """Search across: tasks (state.json), TASK_LOG tail, and 5WHY incident chunks.

    This is intentionally simple and fast; it is not meant to be a full-text engine.
    """

    qn = _norm_q(q)
    if not qn:
        return {"q": qn, "results": []}

    results: list[dict[str, Any]] = []

    # Tasks: use exported dashboard state if present (cheap).
    st: dict[str, Any] = {}
    try:
        if STATE.exists():
            st = json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        st = {}

    for t in (st.get("tasks") or []):
        if len(results) >= limit:
            break
        hay = f"T{t.get('id')} {t.get('title','')} {t.get('description','')} {t.get('details','')}"
        if _match(hay, qn):
            results.append(
                {
                    "kind": "task",
                    "ref": f"T{t.get('id')}",
                    "title": t.get("title") or "",
                    "snippet": (t.get("details") or t.get("description") or "")[:260],
                }
            )

    # TASK_LOG tail (bounded)
    for ln in _tail_lines(TASK_LOG, max_lines=1600):
        if len(results) >= limit:
            break
        if _match(ln, qn):
            results.append({"kind": "tasklog", "ref": "TASK_LOG", "title": "TASK_LOG.md", "snippet": ln[:360]})

    # 5WHY incident chunks (exported by scripts/5why_export_incidents.py)
    chunks = ROOT / "data/5why/incident_chunks.jsonl"
    if chunks.exists():
        try:
            with chunks.open("r", encoding="utf-8", errors="replace") as f:
                for raw in f:
                    if len(results) >= limit:
                        break
                    try:
                        obj = json.loads(raw)
                    except Exception:
                        continue
                    txt = obj.get("text") or ""
                    if _match(txt, qn) or _match(obj.get("title") or "", qn) or _match(obj.get("incidentId") or "", qn):
                        iid = obj.get("incidentId") or ""
                        title = obj.get("title") or ""
                        snippet = txt.strip().splitlines()[0:6]
                        results.append(
                            {
                                "kind": "5why",
                                "ref": iid,
                                "title": title,
                                "snippet": "\n".join(snippet)[:420],
                            }
                        )
        except Exception:
            pass

    return {"q": qn, "results": results}


def build_export_payload(state: dict[str, Any], mode: str = "full") -> dict[str, Any]:
    """Build a stable dashboard export payload for external integrations.

    mode=full  -> include full state payload under `state`
    mode=tasks -> include only task rows + compact summary counters
    """
    tasks = state.get("tasks") or []
    summary = {
        "total": len(tasks),
        "pending": 0,
        "inProgress": 0,
        "blocked": 0,
        "stuck": 0,
        "done": 0,
    }
    for t in tasks:
        st = str(t.get("status") or "").strip().lower()
        if st == "pending":
            summary["pending"] += 1
        elif st == "in-progress":
            summary["inProgress"] += 1
        elif st == "blocked":
            summary["blocked"] += 1
        elif st == "stuck":
            summary["stuck"] += 1
        elif st == "done":
            summary["done"] += 1

    base: dict[str, Any] = {
        "generatedAt": utcnow_iso(),
        "mode": mode,
        "summary": summary,
    }

    if mode == "tasks":
        base["tasks"] = tasks
    else:
        base["state"] = state
    return base


HTML = """<!doctype html>
<html>
<head>
  <meta charset=\"utf-8\" />
  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />
  <title>Taskmaster Dashboard</title>
  <style>
    body { font-family: ui-sans-serif, system-ui, -apple-system; margin: 18px; }
    .row { display:flex; gap:14px; flex-wrap:wrap; align-items:stretch; }
    .card { border:1px solid #ddd; border-radius:10px; padding:12px 14px; }
    .k { font-size: 12px; color:#666; }
    .v { font-size: 22px; font-weight: 650; }
    table { border-collapse: collapse; width: 100%; margin-top: 14px; }
    th, td { border-bottom:1px solid #eee; padding:8px 6px; text-align:left; font-size: 13px; vertical-align:top; }
    th { position: sticky; top: 0; background: #fff; }
    .badge { display:inline-block; padding:2px 8px; border-radius:999px; border:1px solid #ddd; font-size: 12px; }
    .done { background:#ecfdf5; border-color:#a7f3d0; }
    .blocked { background:#fff1f2; border-color:#fecdd3; }
    .inprogress { background:#eff6ff; border-color:#bfdbfe; }
    .pending { background:#fafafa; }
    .stuck { background:#fff7ed; border-color:#fdba74; }
    pre { white-space: pre-wrap; background:#fafafa; border:1px solid #eee; padding:10px; border-radius:10px; }
    input[type=password], input[type=text], textarea, select { width: 100%; box-sizing: border-box; padding: 6px 8px; border-radius: 8px; border:1px solid #ddd; }
    textarea { min-height: 54px; }
    button { padding: 6px 10px; border-radius: 8px; border: 1px solid #ddd; background: #fff; cursor:pointer; }
    button.primary { background: #111827; border-color:#111827; color:#fff; }
    .controls { display:flex; gap:8px; align-items:center; }
    .muted { color:#6b7280; font-size:12px; }
    .toast { position: fixed; right: 18px; bottom: 18px; border:1px solid #ddd; background:#fff; padding: 10px 12px; border-radius: 10px; max-width: 420px; box-shadow: 0 6px 18px rgba(0,0,0,.08); display:none; }

    .tabs { display:flex; gap:8px; flex-wrap:wrap; margin: 10px 0 14px; }
    .tabbtn { padding: 6px 10px; border-radius: 999px; border:1px solid #ddd; background:#fff; font-size: 13px; cursor:pointer; }
    .tabbtn.active { background:#111827; border-color:#111827; color:#fff; }
    .tab { display:none; }
    .tab.active { display:block; }
  </style>
</head>
<body>
  <h2>Taskmaster Dashboard</h2>

  <div class="tabs">
    <button id="tabbtn-overview" class="tabbtn" onclick="setTab('overview')">Overview</button>
    <button id="tabbtn-tasks" class="tabbtn" onclick="setTab('tasks')">Tasks</button>
    <button id="tabbtn-activity" class="tabbtn" onclick="setTab('activity')">Activity</button>
    <button id="tabbtn-automations" class="tabbtn" onclick="setTab('automations')">Automations</button>
  </div>

  <div id="tab-overview" class="tab">
  <div class=\"row\" style=\"margin-bottom:10px\">
    <div class=\"card\" style=\"min-width:320px\">
      <div class=\"k\">Generated</div>
      <div id=\"meta\" class=\"v\" style=\"font-size:14px; font-weight:500\"></div>
      <div class=\"muted\" style=\"margin-top:8px\">Edits are enabled (protected by Tailscale-only bind). If a token is enabled, it will be saved in this browser.</div>
      <div id=\"tokenWrap\" style=\"margin-top:10px; display:none;\">
        <label class=\"k\">Auth token</label>
        <input id=\"token\" type=\"password\" placeholder=\"token\" />
        <div class=\"controls\" style=\"justify-content:flex-end; margin-top:6px;\">
          <button onclick=\"clearToken()\">Clear token</button>
        </div>
      </div>
      <div class=\"controls\" style=\"margin-top:10px\">
        <button class=\"primary\" onclick=\"load()\">Refresh</button>
      </div>
    </div>
    <div class=\"card\" id=\"counts\"></div>
    <div class=\"card\" id=\"hostHealth\" style=\"min-width:320px\"></div>
    <div class=\"card\" id=\"concurrency\" style=\"min-width:320px\"></div>
    <div class=\"card\" id=\"llmUsage\" style=\"min-width:320px\"></div>
    <div class=\"card\" id=\"modelHealthBanner\" style=\"min-width:320px\"></div>
  </div>

  <h3>Global search</h3>
  <div class="row" style="margin-bottom:10px">
    <div class="card" style="min-width:320px; flex:1">
      <div class="k">Search across tasks + TASK_LOG tail + 5WHY incidents</div>
      <div class="row" style="margin-top:8px">
        <div style="min-width:220px; flex:2">
          <label class="k">query</label>
          <input id="global_q" type="text" placeholder="e.g. timeout, device_token_mismatch, T147" />
        </div>
      </div>
      <pre id="global_results" style="margin-top:8px; max-height: 260px; overflow:auto">Type to search…</pre>
      <div class="muted">Tip: <b>⌘/Ctrl+Shift+K</b> to focus global search. Requests auto-cancel while typing.</div>
    </div>
  </div>

  </div> <!-- /tab-overview -->

  <div id="tab-automations" class="tab">
    <h3>Automations</h3>
    <div class="row" style="margin-bottom:10px">
      <div class="card" style="min-width:320px; flex:1">
        <div class="k">Cron jobs</div>
        <div class="row" style="margin-top:8px">
          <div style="min-width:220px; flex:2">
            <label class="k">search</label>
            <input id="cron_q" type="text" placeholder="name/id (e.g. worker, progress, ef5d)" />
          </div>
          <div style="min-width:180px; flex:1">
            <label class="k">filter</label>
            <select id="cron_filter">
              <option value="">all</option>
              <option value="errors">errors only</option>
              <option value="enabled">enabled only</option>
              <option value="disabled">disabled only</option>
            </select>
          </div>
        </div>
        <div class="muted" style="margin-top:8px">Sort: errors desc → status (error first) → last-run age desc.</div>
        <div style="overflow:auto; margin-top:10px; max-height: 520px;">
          <table id="cronTable" style="margin-top:0">
            <thead>
              <tr>
                <th>Name</th>
                <th style="width:80px">Enabled</th>
                <th style="width:150px">Cadence</th>
                <th style="width:130px">Last run</th>
                <th style="width:90px">Dur</th>
                <th style="width:90px">Status</th>
                <th style="width:90px">Errs</th>
                <th style="width:130px">Next run</th>
                <th style="width:90px">Timeout</th>
                <th style="width:200px">Model</th>
                <th style="width:120px">Raw</th>
              </tr>
            </thead>
            <tbody id="cronTableBody"></tbody>
          </table>
        </div>
      </div>
    </div>

    <div class="row" style="margin-bottom:10px">
      <div class="card" style="min-width:320px; flex:1">
        <div class="k">Cron runtime telemetry</div>
        <pre id="cronTelemetry" style="margin-top:8px; max-height: 220px; overflow:auto"></pre>
      </div>
      <div class="card" style="min-width:320px; flex:1">
        <div class="k">Model health / fallback observability</div>
        <pre id="modelObservability" style="margin-top:8px; max-height: 160px; overflow:auto"></pre>
        <div style="overflow:auto; margin-top:8px; max-height: 160px;">
          <table style="margin-top:0">
            <thead>
              <tr>
                <th>Job</th>
                <th style="width:70px">Status</th>
                <th style="width:50px">CE</th>
                <th style="width:70px">Age</th>
                <th>Error excerpt</th>
              </tr>
            </thead>
            <tbody id="modelObservabilityTableBody"></tbody>
          </table>
        </div>
      </div>
      <div class="card" style="min-width:320px; flex:1">
        <div class="k">5WHY incident timeline (headings)</div>
        <pre id="incidents" style="margin-top:8px; max-height: 220px; overflow:auto"></pre>
      </div>
      <div class="card" style="min-width:320px; flex:1">
        <div class="k">Sessions (recent)</div>
        <div class="row" style="margin-top:8px">
          <div style="min-width:180px; flex:1">
            <label class="k">agent</label>
            <select id="sess_agent">
              <option value="">all</option>
            </select>
          </div>
        </div>
        <pre id="sessions" style="margin-top:8px; max-height: 220px; overflow:auto"></pre>
        <div class="row" style="margin-top:8px">
          <div style="min-width:220px; flex:2">
            <label class="k">sessionKey</label>
            <input id="sess_key" type="text" placeholder="agent:main:..." />
          </div>
          <div style="min-width:140px; flex:1">
            <label class="k">tag</label>
            <input id="sess_tag" type="text" placeholder="Kas DM" />
          </div>
        </div>
        <div class="controls" style="justify-content:flex-end; margin-top:8px">
          <button onclick="clearSessionTag()">Clear tag</button>
          <button class="primary" onclick="saveSessionTag()">Save tag</button>
        </div>
        <div class="muted" style="margin-top:8px">Best-effort: reads local agent session index; no message contents.</div>
      </div>
    </div>
  </div> <!-- /tab-automations -->

  <div id="tab-tasks" class="tab">
  <h3>Tasks</h3>
  <div id="taskCounts" class="row" style="margin-bottom:8px"></div>
  <div class="row" style="margin-bottom:10px; align-items:center; gap:8px;">
    <div style="max-width:280px; width:100%;">
      <input id="task_q" type="text" placeholder="Search tasks..." oninput="applyTaskFilters()" />
    </div>
    <button onclick="clearTaskFilters()">Clear</button>
    <div class="muted">Tip: press <b>⌘K</b> / <b>Ctrl+K</b> to focus search.</div>
  </div>
  <div class="row" style="margin-bottom:10px">
    <div class="card" style="min-width:360px; flex:1">
      <div class="k">Agent ownership matrix</div>
      <div class="row" style="margin-top:8px">
        <div style="min-width:150px; flex:1">
          <label class="k">agent</label>
          <select id="owner_agent">
            <option value="">all</option>
          </select>
        </div>
        <div style="min-width:150px; flex:1">
          <label class="k">task status</label>
          <select id="owner_status">
            <option value="">all</option>
            <option value="pending">pending</option>
            <option value="in-progress">in-progress</option>
            <option value="blocked">blocked</option>
            <option value="stuck">stuck</option>
            <option value="done">done</option>
          </select>
        </div>
      </div>
      <div id="ownershipMeta" class="muted" style="margin-top:8px">No active assignments.</div>
      <pre id="ownershipRows" style="margin-top:8px; max-height:220px; overflow:auto">NO_DATA</pre>
    </div>
  </div>
  <div class="row" style="align-items:flex-start; gap:12px;">
    <div style="flex:2; min-width:620px;">
      <table>
        <thead>
          <tr><th style=\"width:70px\">ID</th><th>Title</th><th style=\"width:140px\">Status</th><th style=\"width:90px\">Priority</th><th style=\"width:330px\">Actions</th></tr>
        </thead>
        <tbody id=\"tasks\"></tbody>
      </table>
    </div>
    <div id="taskDetailPane" class="card" style="flex:1; min-width:340px; position:sticky; top:12px; max-height:70vh; overflow:auto;">
      <div class="k">Task details</div>
      <div class="muted" style="margin-top:8px">Select a task row to inspect full payload + metadata.</div>
    </div>
  </div>
  </div> <!-- /tab-tasks -->

  <div id="tab-activity" class="tab">
  <h3>Activity feed</h3>
  <div class=\"row\" style=\"margin-bottom:10px\">
    <div class=\"card\" style=\"min-width:320px\">
      <div class=\"k\">Filters (persisted in URL)</div>
      <div class=\"row\" style=\"margin-top:8px\">
        <div style=\"min-width:140px; flex:1\">
          <label class=\"k\">kind</label>
          <select id=\"f_kind\">
            <option value=\"\">all</option>
            <option value=\"status\">status</option>
            <option value=\"note\">note</option>
            <option value=\"tasklog\">tasklog</option>
            <option value=\"cron\">cron</option>
            <option value=\"session\">session</option>
          </select>
        </div>
        <div style=\"min-width:160px; flex:2\">
          <label class=\"k\">task</label>
          <input id=\"f_task\" type=\"text\" placeholder=\"e.g. T133\" />
        </div>
        <div style=\"min-width:160px; flex:1\">
          <label class=\"k\">since (UTC)</label>
          <input id=\"f_since\" type=\"date\" />
        </div>
        <div style=\"min-width:160px; flex:1\">
          <label class=\"k\">until (UTC)</label>
          <input id=\"f_until\" type=\"date\" />
        </div>
      </div>
      <div class=\"controls\" style=\"justify-content:flex-end; margin-top:10px\">
        <button onclick=\"clearActivityFilters()\">Clear</button>
        <button class=\"primary\" onclick=\"applyActivityFilters()\">Apply</button>
      </div>
      <div class=\"muted\" style=\"margin-top:8px\">Tip: press <b>⌘K</b> / <b>Ctrl+K</b> to focus the task filter.</div>
    </div>
    <div class=\"card\" style=\"flex: 1; min-width:320px\">
      <div class=\"k\">Latest events</div>
      <pre id=\"activity\" style=\"margin-top:8px; max-height: 320px; overflow:auto\"></pre>
    </div>
  </div>

  <h3>Recent TASK_LOG tail</h3>
  <pre id=\"log\"></pre>
  </div> <!-- /tab-activity -->

  <div id=\"toast\" class=\"toast\"></div>

<script src="/app.js"></script>
</body>
</html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        # quieter
        return

    def _send(self, code: int, body: bytes, content_type: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj: dict[str, Any]) -> None:
        self._send(code, (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"), "application/json")

    def _require_token(self) -> bool:
        expected = os.environ.get("DASH_TOKEN", "").strip()
        # Safety default: if DASH_TOKEN is not configured, keep POST endpoints disabled.
        if not expected:
            return False
        got = (self.headers.get("X-Auth-Token") or "").strip()
        return got == expected

    def do_GET(self):  # noqa: N802
        u = urlparse(self.path)
        path = u.path
        qs = parse_qs(u.query or "")

        if path in ("/", "/index.html"):
            self._send(200, HTML.encode("utf-8"), "text/html; charset=utf-8")
            return
        if path == "/app.js":
            body = APP_JS.read_bytes() if APP_JS.exists() else b"// missing app.js\n"
            self._send(200, body, "application/javascript; charset=utf-8")
            return
        if path == "/api/healthz":
            has_state = STATE.exists() or (_LAST_STATE_BYTES is not None)
            age_ms = int((time.time() - _LAST_STATE_TS) * 1000) if _LAST_STATE_TS else None
            self._json(
                200 if has_state else 503,
                {
                    "ok": has_state,
                    "stateAvailable": has_state,
                    "stateAgeMs": age_ms,
                },
            )
            return
        if path == "/api/state.json":
            started_ts = time.time()
            # Serve cached snapshot immediately; exporter runs out-of-band.
            data, degraded, fallback_reason = _read_state_snapshot()
            if not data:
                self._json(500, {"error": "state not found"})
                return
            meta = _state_meta(degraded=degraded, fallback_reason=fallback_reason, started_ts=started_ts)
            payload = _inject_state_meta(data, meta)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-State-Fallback", "1" if degraded else "0")
            self.send_header("X-State-Fallback-Reason", fallback_reason or "none")
            self.send_header("X-State-Freshness-Age-Sec", str(meta.get("freshnessAgeSec")))
            self.send_header("X-Response-Ceiling-Breached", "1" if meta.get("responseCeilingBreached") else "0")
            self.end_headers()
            self.wfile.write(payload)
            return
        if path in {"/api/export", "/api/export.json"}:
            started_ts = time.time()
            # Keep export endpoint responsive; rely on last snapshot/fallback cache.
            data, degraded, fallback_reason = _read_state_snapshot()
            if not data:
                self._json(500, {"error": "state not found"})
                return
            try:
                state = json.loads(data.decode("utf-8"))
            except Exception:
                self._json(500, {"error": "invalid state payload"})
                return
            mode = ((qs.get("mode") or ["full"])[0] or "full").strip().lower()
            if mode not in {"full", "tasks"}:
                self._json(400, {"error": "invalid mode", "allowed": ["full", "tasks"]})
                return
            payload = build_export_payload(state if isinstance(state, dict) else {}, mode=mode)
            payload["meta"] = _state_meta(degraded=degraded, fallback_reason=fallback_reason, started_ts=started_ts)
            self._json(200, payload)
            return
        if path == "/api/search":
            q = (qs.get("q") or [""])[0]
            self._json(200, global_search(str(q), limit=40))
            return
        self._send(404, b"not found", "text/plain; charset=utf-8")

    def do_POST(self):  # noqa: N802
        if not self._require_token():
            self._json(401, {"error": "unauthorized"})
            return

        path = self.path.split("?", 1)[0]
        m_status = re.match(r"^/api/task/(\d+)/status$", path)
        m_note = re.match(r"^/api/task/(\d+)/note$", path)
        m_tag = re.match(r"^/api/session/tag$", path)
        if not (m_status or m_note or m_tag):
            self._json(404, {"error": "not found"})
            return

        length = int(self.headers.get("Content-Length") or "0")
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception:
            self._json(400, {"error": "invalid json"})
            return

        who = "Kas (dashboard)"
        now = utcnow_iso()

        if m_tag:
            session_key = str((body.get("sessionKey") or "")).strip()
            tag_raw = body.get("tag")
            if not session_key:
                self._json(400, {"error": "sessionKey required"})
                return

            tags_obj = load_session_tags()
            old_val = tags_obj.get(session_key)

            # Normalize tag payload: string -> [string], array -> deduped array.
            tags: list[str] = []
            if isinstance(tag_raw, str):
                s = tag_raw.strip()
                if s:
                    tags = [s]
            elif isinstance(tag_raw, list):
                seen: set[str] = set()
                for x in tag_raw:
                    if not isinstance(x, str):
                        continue
                    s = x.strip()
                    if not s or s in seen:
                        continue
                    seen.add(s)
                    tags.append(s)

            if tags:
                tags_obj[session_key] = tags if len(tags) > 1 else tags[0]
            else:
                tags_obj.pop(session_key, None)

            save_session_tags(tags_obj)
            run_export()
            append_event(
                {
                    "ts": now,
                    "kind": "session_tag",
                    "sessionKey": session_key,
                    "from": old_val,
                    "to": (tags if tags else None),
                    "by": who,
                    "source": "dashboard",
                    "sourceType": "human",
                }
            )
            self._json(200, {"ok": True, "sessionKey": session_key, "tag": (tags[0] if len(tags) == 1 else tags) if tags else None})
            return

        task_id = int((m_status or m_note).group(1))

        # Mutations are small; we keep it simple but safe: backup + atomic write.
        obj = load_tasks()
        task = find_task(obj, task_id)
        if not task:
            self._json(404, {"error": f"task {task_id} not found"})
            return

        backup_file(TASKMASTER)

        if m_status:
            status = (body.get("status") or "").strip()
            if status not in ALLOWED_STATUS:
                self._json(400, {"error": "invalid status"})
                return
            old = task.get("status", "pending")
            task["status"] = status

            now_ms = utcnow_ms()
            task["updatedAtMs"] = now_ms
            if old == "pending" and status == "in-progress" and task.get("startedAtMs") is None:
                task["startedAtMs"] = now_ms
            if status == "done":
                if task.get("completedAtMs") is None:
                    task["completedAtMs"] = now_ms
                if task.get("startedAtMs") is None:
                    task["startedAtMs"] = now_ms

            # Persist stable task metadata for UI even if TASK_LOG is trimmed.
            meta = load_task_meta()
            key = str(task_id)
            entry = meta.get(key) if isinstance(meta.get(key), dict) else {}
            if not isinstance(entry, dict):
                entry = {}
            entry.setdefault("createdAtMs", task.get("createdAtMs") or now_ms)
            entry["updatedAtMs"] = now_ms
            if task.get("startedAtMs") is not None:
                entry.setdefault("startedAtMs", task.get("startedAtMs"))
            if task.get("completedAtMs") is not None:
                entry.setdefault("completedAtMs", task.get("completedAtMs"))
            meta[key] = entry
            save_task_meta(meta)

            save_tasks(obj)
            run_sync()
            append_task_log(f"- {now} UTC | source: dashboard | task: T{task_id} | action: status change | from: {old} | to: {status} | by: {who}")
            append_event({"ts": now, "kind": "status", "task": f"T{task_id}", "from": old, "to": status, "by": who, "source": "dashboard", "sourceType": "human"})
            self._json(200, {"ok": True, "taskId": task_id, "from": old, "to": status})
            return

        if m_note:
            note = (body.get("note") or "").strip()
            if not note:
                self._json(400, {"error": "note empty"})
                return
            now_ms = utcnow_ms()
            task["updatedAtMs"] = now_ms

            meta = load_task_meta()
            key = str(task_id)
            entry = meta.get(key) if isinstance(meta.get(key), dict) else {}
            if not isinstance(entry, dict):
                entry = {}
            entry.setdefault("createdAtMs", task.get("createdAtMs") or now_ms)
            entry["updatedAtMs"] = now_ms
            if task.get("startedAtMs") is not None:
                entry.setdefault("startedAtMs", task.get("startedAtMs"))
            if task.get("completedAtMs") is not None:
                entry.setdefault("completedAtMs", task.get("completedAtMs"))
            meta[key] = entry
            save_task_meta(meta)

            save_tasks(obj)
            run_sync()
            append_task_log(f"- {now} UTC | source: dashboard | task: T{task_id} | note: {note} | by: {who}")
            append_event({"ts": now, "kind": "note", "task": f"T{task_id}", "note": note, "by": who, "source": "dashboard", "sourceType": "human"})
            self._json(200, {"ok": True, "taskId": task_id})
            return


def _write_startup_health(ok: bool, host: str, port: int, checks: list[dict[str, Any]], remediation: list[str]) -> None:
    payload = {
        "ts": utcnow_iso(),
        "ok": bool(ok),
        "bind": host,
        "port": int(port),
        "checks": checks,
        "remediation": remediation,
    }
    STARTUP_HEALTH.parent.mkdir(parents=True, exist_ok=True)
    tmp = STARTUP_HEALTH.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(STARTUP_HEALTH)


def _tailscale_ipv4s() -> list[str]:
    try:
        out = subprocess.check_output(["tailscale", "ip", "-4"], text=True, stderr=subprocess.DEVNULL, timeout=3)
        vals = [ln.strip() for ln in out.splitlines() if ln.strip()]
        if vals:
            return vals
    except Exception:
        pass
    try:
        out = subprocess.check_output(["ip", "-4", "addr", "show", "dev", "tailscale0"], text=True, stderr=subprocess.DEVNULL, timeout=3)
        vals: list[str] = []
        for ln in out.splitlines():
            m = re.search(r"inet\s+(\d+\.\d+\.\d+\.\d+)/", ln)
            if m:
                vals.append(m.group(1))
        return vals
    except Exception:
        return []


def validate_startup_or_exit(host: str, port: int) -> None:
    checks: list[dict[str, Any]] = []
    remediation: list[str] = []
    ok = True

    # Bind address must be a concrete IPv4 address (not wildcard/loopback).
    try:
        ip = ipaddress.ip_address(host)
        good = isinstance(ip, ipaddress.IPv4Address) and not ip.is_loopback and not ip.is_unspecified
        checks.append({"name": "bind_ipv4", "ok": good, "detail": host})
        if not good:
            ok = False
            remediation.append("Set DASH_BIND to a concrete Tailscale IPv4 (not 0.0.0.0/127.0.0.1).")
    except Exception:
        ok = False
        checks.append({"name": "bind_ipv4", "ok": False, "detail": host})
        remediation.append("Set DASH_BIND to a valid IPv4 address, e.g. your tailscale ip -4 value.")

    # Port must be usable and in range.
    port_ok = isinstance(port, int) and 1 <= port <= 65535
    checks.append({"name": "port_range", "ok": port_ok, "detail": port})
    if not port_ok:
        ok = False
        remediation.append("Set DASH_PORT to an integer between 1 and 65535.")

    # If tailscale is available, bind must match a local tailscale address.
    ts_ips = _tailscale_ipv4s()
    ts_check_ok = (not ts_ips) or (host in ts_ips)
    checks.append({"name": "tailscale_bind_match", "ok": ts_check_ok, "detail": {"bind": host, "tailscaleIps": ts_ips}})
    if not ts_check_ok:
        ok = False
        remediation.append("DASH_BIND is not present on tailscale0. Run 'tailscale ip -4' and update DASH_BIND.")

    # Ensure socket bindability before serving.
    sock_ok = False
    sock_detail: str | None = None
    if port_ok:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind((host, port))
            sock_ok = True
        except Exception as exc:
            sock_detail = str(exc)
        finally:
            s.close()
    checks.append({"name": "bind_probe", "ok": sock_ok, "detail": sock_detail or f"{host}:{port}"})
    if not sock_ok:
        ok = False
        remediation.append("Address/port bind probe failed; verify interface exists and port is free.")

    _write_startup_health(ok=ok, host=host, port=port, checks=checks, remediation=remediation)
    if not ok:
        msg = {
            "error": "dashboard_startup_invariant_failed",
            "bind": host,
            "port": port,
            "checks": checks,
            "remediation": remediation,
            "healthFile": str(STARTUP_HEALTH),
        }
        print(json.dumps(msg, ensure_ascii=False), flush=True)
        raise SystemExit(2)


def main() -> None:
    host = os.environ.get("DASH_BIND", "100.71.71.17")
    try:
        port = int(os.environ.get("DASH_PORT", "3000"))
    except Exception:
        port = -1
    validate_startup_or_exit(host=host, port=port)
    httpd = ThreadingHTTPServer((host, port), Handler)
    print(f"listening on http://{host}:{port}")
    httpd.serve_forever()


if __name__ == "__main__":
    main()
