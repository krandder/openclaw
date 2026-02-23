#!/usr/bin/env python3
"""Local task dashboard (bind 127.0.0.1).

Serves:
  GET  /             -> minimal HTML UI
  GET  /api/state    -> JSON state contract (execs task_state_contract.py)
  POST /api/task     -> update a task status + append a note (token required)
  POST /api/cmd      -> run an allowlisted command (token required)
  POST /api/cron     -> enable/disable/edit cron schedule (token required)
  POST /api/cron/run -> run cron job immediately (token required)

No external deps.

Usage:
  scripts/task_dashboard.py --port 8765

Notes:
- By default the UI is read-only.
- Mutations and commands via POST require TASK_DASHBOARD_TOKEN (even if binding localhost).
- Output intentionally avoids secrets.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

WORKSPACE = Path(__file__).resolve().parents[1]
STATE_SCRIPT = WORKSPACE / "scripts" / "task_state_contract.py"
TASKS_JSON = WORKSPACE / ".taskmaster" / "tasks" / "tasks.json"
TASK_NOTES_DIR = WORKSPACE / ".taskmaster" / "tasks"


def _parse_duration_to_cli(s: str) -> str:
    """Parse a human duration and return a normalized string for `openclaw cron edit --every`.

    We keep this intentionally small: accept:
    - raw OpenClaw CLI durations (e.g. "10m", "2h", "30s")
    - milliseconds as an integer string (e.g. "600000") which we convert to "600000ms"

    Raises ValueError on invalid input.
    """

    s = (s or "").strip()
    if not s:
        raise ValueError("empty_duration")

    # already a duration token
    suffixes = ("ms", "s", "m", "h", "d")
    if any(s.endswith(x) for x in suffixes):
        return s

    # integer milliseconds
    if s.isdigit():
        return f"{s}ms"

    raise ValueError("invalid_duration")


INDEX_HTML = """<!doctype html>
<html lang=\"en\">
<head>
  <meta charset=\"utf-8\" />
  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />
  <title>OpenClaw – Task Dashboard (Local)</title>
  <style>
    body { font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Helvetica, Arial; margin: 20px; }
    .row { display:flex; gap:16px; flex-wrap: wrap; }
    .card { border:1px solid #ddd; border-radius:10px; padding:12px 14px; min-width: 220px; }
    .muted { color:#666; }
    table { border-collapse: collapse; width: 100%; }
    th, td { border-bottom: 1px solid #eee; text-align: left; padding: 8px; vertical-align: top; }
    th { position: sticky; top: 0; background: #fff; }
    .pill { display:inline-block; padding: 2px 8px; border-radius: 999px; font-size: 12px; border:1px solid #ddd; }
    .s-done { background:#e8fff0; border-color:#bde6c8; }
    .s-inprogress { background:#fff7e6; border-color:#f1d090; }
    .s-pending { background:#eef5ff; border-color:#bcd4ff; }
    .s-blocked { background:#ffecec; border-color:#ffbcbc; }
    .s-stuck { background:#fff7ed; border-color:#fdba74; }
    code, pre { background:#f6f6f6; padding: 1px 5px; border-radius: 6px; }
    pre { padding: 10px 12px; overflow: auto; }
    .toolbar { display:flex; gap:10px; align-items:center; margin: 8px 0 18px; flex-wrap: wrap; }
    button { padding: 6px 10px; border-radius: 8px; border:1px solid #ccc; background:#fff; cursor:pointer; }
    button:hover { background:#f6f6f6; }
    .btn-mini { padding: 4px 8px; border-radius: 8px; font-size: 12px; }
    .btn-danger { border-color: #ffbcbc; }
    .btn-ok { border-color: #bde6c8; }
    .note-box { display:flex; gap:8px; align-items:center; flex-wrap: wrap; }
    input[type=text] { padding: 6px 8px; border-radius: 8px; border:1px solid #ccc; min-width: 260px; }
  </style>
</head>
<body>
  <h1>OpenClaw – Task Dashboard</h1>
  <div class=\"muted\">Local-only view. Data source: <code>/api/state</code></div>

  <div class=\"toolbar\">
    <button id=\"refresh\">Refresh</button>
    <button id=\"cmd-health\">Run health</button>
    <button id=\"cmd-restart\" class=\"btn-danger\">Restart OpenClaw gateway</button>
    <div class=\"muted\" id=\"gen\"></div>
    <div class=\"muted\" id=\"mut\"></div>
  </div>

  <details style=\"margin: 0 0 18px\">
    <summary>Last command output</summary>
    <pre id=\"cmdout\" class=\"muted\">(none)</pre>
  </details>

  <div class=\"row\" id=\"cards\"></div>

  <h2>Tasks</h2>
  <table>
    <thead>
      <tr>
        <th style=\"width:70px\">ID</th>
        <th style=\"width:130px\">Status</th>
        <th>Title</th>
        <th style=\"width:110px\">Priority</th>
        <th style=\"width:260px\">Actions</th>
      </tr>
    </thead>
    <tbody id=\"tasks\"></tbody>
  </table>

  <h2>Incidents (5WHY)</h2>
  <div class=\"muted\">Read-only view from <code>5WHY.md</code>. LastRecurrence is best-effort from <code>data/recurrence/signatures.json</code>.</div>
  <table>
    <thead>
      <tr>
        <th style=\"width:120px\">ID</th>
        <th style=\"width:110px\">State</th>
        <th>Title</th>
        <th style=\"width:140px\">Linked tasks</th>
        <th style=\"width:220px\">Owner / deadline</th>
        <th style=\"width:120px\">Metrics</th>
        <th style=\"width:220px\">LastRecurrence</th>
      </tr>
    </thead>
    <tbody id=\"incidents\"></tbody>
  </table>

  <h2>Services</h2>
  <table>
    <thead>
      <tr>
        <th>Name</th>
        <th>Active</th>
        <th>Sub</th>
        <th>PID</th>
        <th>UnitFile</th>
        <th>Result</th>
      </tr>
    </thead>
    <tbody id=\"svcs\"></tbody>
  </table>

  <h2>Notifications (cron)</h2>
  <div class=\"muted\">Enabled cron jobs that may send reminders/digests. You can toggle/edit schedules here (token required). (Epoch-ms timestamps are shown raw.)</div>
  <table>
    <thead>
      <tr>
        <th style=\"width:140px\">NextRunAtMs</th>
        <th style=\"width:140px\">LastRunAtMs</th>
        <th style=\"width:90px\">LastStatus</th>
        <th>Name</th>
        <th style=\"width:180px\">Schedule</th>
        <th style=\"width:240px\">Actions</th>
        <th>Recent runs</th>
      </tr>
    </thead>
    <tbody id=\"crons\"></tbody>
  </table>

<script>
const el = (id) => document.getElementById(id);
const esc = (s) => String(s ?? '').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');

function statusPill(s) {
  const cls = (s === 'done') ? 'pill s-done'
    : (s === 'in-progress') ? 'pill s-inprogress'
    : (s === 'pending') ? 'pill s-pending'
    : (s === 'blocked') ? 'pill s-blocked'
    : (s === 'stuck') ? 'pill s-stuck'
    : 'pill';
  return `<span class="${cls}">${esc(s)}</span>`;
}

async function updateTask(id, status) {
  const note = (document.getElementById(`note-${id}`)?.value || '').trim();
  const ok = confirm(`Update T${id} -> ${status}?` + (note ? `\n\nNote: ${note}` : ''));
  if (!ok) return;
  try {
    await postJSON('/api/task', { id, status, note });
  } catch (e) {
    alert(String(e));
    return;
  }
  await refresh();
}

async function runCmd(name) {
  const label = (name === 'health') ? 'Run health?' : 'Restart OpenClaw gateway?';
  const ok = confirm(label + `\n\nCommand: ${name}`);
  if (!ok) return;

  try {
    const j = await postJSON('/api/cmd', { name });
    el('cmdout').textContent = (j.stdout || j.stderr || '(ok)');
  } catch (e) {
    el('cmdout').textContent = String(e);
    alert(String(e));
    return;
  }

  await refresh();
}

async function postJSON(path, obj) {
  const r = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(obj),
  });
  const t = await r.text();
  if (!r.ok) throw new Error(`HTTP ${r.status}: ${t}`);
  try { return JSON.parse(t); } catch { return t; }
}

async function refresh() {
  const r = await fetch('/api/state', { cache: 'no-store' });
  const j = await r.json();

  el('gen').textContent = `generated_at: ${j.generated_at}`;

  // Surface whether mutations are enabled (token present) based on the server-side state.
  // We avoid exposing the token itself.
  const mut = (j.dashboard && j.dashboard.mutations) ? j.dashboard.mutations : 'unknown';
  el('mut').textContent = `mutations: ${mut}`;

  // Disable command buttons if mutations aren't enabled (token not set)
  const disabled = (mut !== 'enabled');
  el('cmd-health').disabled = disabled;
  el('cmd-restart').disabled = disabled;

  const c = j.tasks.counts;
  el('cards').innerHTML = [
    ['Pending', c.pending],
    ['In-progress', c['in-progress']],
    ['Blocked', c.blocked],
    ['Done', c.done],
  ].map(([k,v]) => `<div class="card"><div class="muted">${esc(k)}</div><div style="font-size:28px; font-weight:700">${esc(v)}</div></div>`).join('');

  el('tasks').innerHTML = j.tasks.items.map(t => {
    const actionsDisabled = (mut !== 'enabled') ? 'disabled' : '';
    const noteInput = `<input ${actionsDisabled} type="text" id="note-${esc(t.id)}" placeholder="optional note (appends to .taskmaster/tasks/task-${esc(t.id)}-notes.md)" />`;
    const btns = `
      <button ${actionsDisabled} class="btn-mini btn-ok" onclick="updateTask(${esc(t.id)}, 'done')">Done</button>
      <button ${actionsDisabled} class="btn-mini btn-danger" onclick="updateTask(${esc(t.id)}, 'blocked')">Blocked</button>
      <button ${actionsDisabled} class="btn-mini" onclick="updateTask(${esc(t.id)}, 'stuck')">Stuck</button>
      <button ${actionsDisabled} class="btn-mini" onclick="updateTask(${esc(t.id)}, 'in-progress')">In-progress</button>
      <button ${actionsDisabled} class="btn-mini" onclick="updateTask(${esc(t.id)}, 'pending')">Pending</button>
    `;
    return `<tr>
      <td>${esc(t.id)}</td>
      <td>${statusPill(t.status)}</td>
      <td>
        <div>${esc(t.title)}</div>
        <div class="muted" style="font-size:12px; margin-top:3px">
          ${(() => {
            const fmt = (ms) => {
              if (ms == null) return '';
              try { return new Date(ms).toISOString().replace('T',' ').replace('Z',' UTC').slice(0, 16) + ' UTC'; }
              catch { return String(ms); }
            };
            const parts = [];
            if (t.createdAtMs != null) parts.push(`Added: ${fmt(t.createdAtMs)}`);
            if (t.startedAtMs != null) parts.push(`Started: ${fmt(t.startedAtMs)}`);
            if (t.updatedAtMs != null) parts.push(`Updated: ${fmt(t.updatedAtMs)}`);
            return parts.length ? parts.join(' • ') : '';
          })()}
        </div>
        <details style="margin-top:6px">
          <summary class="muted" style="cursor:pointer">Details</summary>
          <div style="margin-top:8px; font-size:12px; line-height:1.4">
            ${(() => {
              const fmt = (ms) => {
                if (ms == null) return '';
                try { return new Date(ms).toISOString().replace('T',' ').replace('Z',' UTC'); }
                catch { return String(ms); }
              };
              const kv = [];
              if (t.description) kv.push(`<div><b>Description:</b> ${esc(t.description)}</div>`);
              if (t.details) kv.push(`<div><b>Details:</b> ${esc(t.details)}</div>`);
              if (Array.isArray(t.dependencies) && t.dependencies.length) kv.push(`<div><b>Dependencies:</b> ${esc(t.dependencies.map(x => `T${x}`).join(', '))}</div>`);
              if (t.blocker) kv.push(`<div><b>Blocker:</b> ${esc(t.blocker)}</div>`);
              if (t.blockerDetails) kv.push(`<div><b>Blocker details:</b> ${esc(t.blockerDetails)}</div>`);
              if (Array.isArray(t.tags) && t.tags.length) kv.push(`<div><b>Tags:</b> ${esc(t.tags.join(', '))}</div>`);
              const ts = [];
              if (t.createdAtMs != null) ts.push(`created=${fmt(t.createdAtMs)}`);
              if (t.updatedAtMs != null) ts.push(`updated=${fmt(t.updatedAtMs)}`);
              if (t.startedAtMs != null) ts.push(`started=${fmt(t.startedAtMs)}`);
              if (t.blockedAtMs != null) ts.push(`blocked=${fmt(t.blockedAtMs)}`);
              if (t.completedAtMs != null) ts.push(`completed=${fmt(t.completedAtMs)}`);
              if (ts.length) kv.push(`<div><b>Timestamps:</b> ${esc(ts.join(' • '))}</div>`);
              return kv.length ? kv.join('') : `<div class="muted">(no extra details)</div>`;
            })()}
          </div>
        </details>
      </td>
      <td>${esc(t.priority ?? '')}</td>
      <td>
        <div class="note-box">${noteInput}${btns}</div>
      </td>
    </tr>`;
  }).join('');

  const inc = (j.incidents && j.incidents.ok) ? (j.incidents.items || []) : [];
  el('incidents').innerHTML = inc.map(x => {
    const tasks = (x.linkedTasks || []).map(n => `T${n}`).join(', ');
    const od = [x.owner, x.deadline].filter(Boolean).join(' / ');
    const metrics = (x.metricsDefined === true) ? 'defined' : 'missing';
    const state = (x.state || '');
    return `<tr>
      <td><code>${esc(x.id || '')}</code></td>
      <td>${esc(state)}</td>
      <td>${esc(x.title || '')}</td>
      <td>${esc(tasks)}</td>
      <td>${esc(od)}</td>
      <td>${esc(metrics)}</td>
      <td>${esc(x.lastRecurrence || '')}</td>
    </tr>`;
  }).join('') || `<tr><td colspan="7" class="muted">(no incidents parsed)</td></tr>`;

  el('svcs').innerHTML = (j.services.systemd_user || []).map(s => {
    return `<tr>
      <td>${esc(s.name)}</td>
      <td>${esc(s.ActiveState ?? '')}</td>
      <td>${esc(s.SubState ?? '')}</td>
      <td>${esc(s.ExecMainPID ?? '')}</td>
      <td>${esc(s.UnitFileState ?? '')}</td>
      <td>${esc(s.Result ?? '')}</td>
    </tr>`;
  }).join('');

  const cron = (j.notifications && j.notifications.cron && j.notifications.cron.ok)
    ? (j.notifications.cron.enabled || [])
    : [];

  const schedLabel = (s) => {
    if (!s) return '';
    if (s.kind === 'cron') return `${s.expr || ''} (${s.tz || 'UTC'})`;
    if (s.kind === 'every') return `every ${s.everyMs}ms`;
    if (s.kind === 'at') return `at ${s.at || ''}`;
    return JSON.stringify(s);
  };

  const fmtRuns = (rr) => {
    if (!rr || rr.ok !== true) return '';
    const entries = rr.entries || [];
    if (!entries.length) return '(no runs yet)';
    return entries.map(e => {
      const parts = [];
      if (e.status) parts.push(e.status);
      if (e.runAtMs) parts.push(`runAtMs=${e.runAtMs}`);
      if (e.durationMs != null) parts.push(`dur=${e.durationMs}ms`);
      if (e.sessionKey) parts.push(`sessionKey=${e.sessionKey}`);
      return parts.join(' | ');
    }).join('\n');
  };

  const cronActions = (c) => {
    const disabled = (mut !== 'enabled');
    const en = (c.enabled === true);
    const toggleLabel = en ? 'Disable' : 'Enable';
    const toggleStatus = en ? 'disable' : 'enable';
    const id = c.id;
    const cronId = `cronexpr-${id}`;
    const tzId = `crontz-${id}`;
    const everyId = `every-${id}`;

    const toggleBtn = `<button class="btn-mini ${en ? 'btn-danger' : 'btn-ok'}" ${disabled ? 'disabled' : ''} onclick="toggleCron('${esc(id)}','${toggleStatus}')">${toggleLabel}</button>`;
    const runBtn = `<button class="btn-mini" ${disabled ? 'disabled' : ''} onclick="runCronNow('${esc(id)}')">Run now</button>`;

    const cronInput = `<input ${disabled ? 'disabled' : ''} type="text" id="${cronId}" placeholder="cron expr" style="min-width:160px" />`;
    const tzInput = `<input ${disabled ? 'disabled' : ''} type="text" id="${tzId}" placeholder="tz (optional)" style="min-width:120px" />`;
    const cronBtn = `<button class="btn-mini" ${disabled ? 'disabled' : ''} onclick="setCronExpr('${esc(id)}')">Set cron</button>`;

    const everyInput = `<input ${disabled ? 'disabled' : ''} type="text" id="${everyId}" placeholder="every (e.g. 10m)" style="min-width:140px" />`;
    const everyBtn = `<button class="btn-mini" ${disabled ? 'disabled' : ''} onclick="setEvery('${esc(id)}')">Set every</button>`;

    return `<div class="note-box">${toggleBtn}${runBtn}${cronInput}${tzInput}${cronBtn}${everyInput}${everyBtn}</div>`;
  };

  el('crons').innerHTML = cron.map(c => {
    return `<tr>
      <td>${esc(c.nextRunAtMs ?? '')}</td>
      <td>${esc(c.lastRunAtMs ?? '')}</td>
      <td>${esc(c.lastStatus ?? '')}</td>
      <td>${esc(c.name ?? '')}</td>
      <td>${esc(schedLabel(c.schedule))}</td>
      <td>${cronActions(c)}</td>
      <td><pre class="muted" style="margin:0">${esc(fmtRuns(c.recentRuns))}</pre></td>
    </tr>`;
  }).join('') || `<tr><td colspan="7" class="muted">(no enabled cron jobs or cron list unavailable)</td></tr>`;
}

async function toggleCron(id, op) {
  const ok = confirm(`${op} cron job ${id}?`);
  if (!ok) return;
  try {
    await postJSON('/api/cron', { id, op });
  } catch (e) {
    alert(String(e));
    return;
  }
  await refresh();
}

async function runCronNow(id) {
  const ok = confirm(`Run cron job now?\n\nJob: ${id}`);
  if (!ok) return;
  try {
    await postJSON('/api/cron/run', { id });
  } catch (e) {
    alert(String(e));
    return;
  }
  await refresh();
}

async function setCronExpr(id) {
  const expr = (document.getElementById(`cronexpr-${id}`)?.value || '').trim();
  const tz = (document.getElementById(`crontz-${id}`)?.value || '').trim();
  if (!expr) { alert('cron expr required'); return; }
  const ok = confirm(`Set cron schedule?\n\nJob: ${id}\nExpr: ${expr}` + (tz ? `\nTZ: ${tz}` : ''));
  if (!ok) return;
  try {
    await postJSON('/api/cron', { id, op: 'set_cron', expr, tz });
  } catch (e) {
    alert(String(e));
    return;
  }
  await refresh();
}

async function setEvery(id) {
  const every = (document.getElementById(`every-${id}`)?.value || '').trim();
  if (!every) { alert('every duration required (e.g. 10m)'); return; }
  const ok = confirm(`Set interval schedule?\n\nJob: ${id}\nEvery: ${every}`);
  if (!ok) return;
  try {
    await postJSON('/api/cron', { id, op: 'set_every', every });
  } catch (e) {
    alert(String(e));
    return;
  }
  await refresh();
}

el('refresh').addEventListener('click', refresh);
el('cmd-health').addEventListener('click', () => runCmd('health'));
el('cmd-restart').addEventListener('click', () => runCmd('restart_openclaw_gateway'));
refresh().catch(e => {
  el('gen').textContent = `error: ${e}`;
});
</script>
</body>
</html>
"""


def run_state_contract(timeout: int = 10) -> dict:
    if not STATE_SCRIPT.exists():
        return {
            "schema": "openclaw.task_state.v1",
            "generated_at": None,
            "error": "missing_state_script",
            "path": str(STATE_SCRIPT),
        }
    p = subprocess.run(
        ["python3", str(STATE_SCRIPT)],
        cwd=str(WORKSPACE),
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if p.returncode != 0:
        return {
            "schema": "openclaw.task_state.v1",
            "generated_at": None,
            "error": "state_script_failed",
            "returncode": p.returncode,
            "stderr": p.stderr.strip(),
        }
    return json.loads(p.stdout)


def _load_tasks_json() -> dict:
    return json.loads(TASKS_JSON.read_text(encoding="utf-8"))


def _save_tasks_json(data: dict) -> None:
    TASKS_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _append_task_note(task_id: int, note: str) -> Path:
    TASK_NOTES_DIR.mkdir(parents=True, exist_ok=True)
    path = TASK_NOTES_DIR / f"task-{task_id}-notes.md"
    ts = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())
    with path.open("a", encoding="utf-8") as f:
        f.write(f"- {ts} | {note.strip()}\n")
    return path


def _run_allowlisted_cmd(name: str) -> dict:
    """Run an allowlisted command and return structured output.

    Safety properties:
    - allowlist only
    - short timeouts
    - no shell=True
    - runs in WORKSPACE
    """

    cmds: dict[str, dict] = {
        "health": {
            "timeout": 12,
            "argv": [
                ["openclaw", "status"],
                ["openclaw", "gateway", "status"],
            ],
        },
        "restart_openclaw_gateway": {
            "timeout": 35,
            "argv": [
                ["bash", str(WORKSPACE / "scripts" / "ops_gateway_restart_safe.sh")],
            ],
        },
    }

    if name not in cmds:
        raise ValueError("unknown_cmd")

    timeout = int(cmds[name]["timeout"])
    parts = []
    stderr_all = []
    for argv in cmds[name]["argv"]:
        try:
            p = subprocess.run(
                argv,
                cwd=str(WORKSPACE),
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            hdr = f"$ {' '.join(argv)}\n"
            out = (p.stdout or "").rstrip()
            err = (p.stderr or "").rstrip()
            parts.append(hdr + (out + "\n" if out else ""))
            if err:
                stderr_all.append(hdr + err)
        except FileNotFoundError:
            parts.append(f"$ {' '.join(argv)}\nERROR: command not found\n")
        except subprocess.TimeoutExpired:
            parts.append(f"$ {' '.join(argv)}\nERROR: timeout after {timeout}s\n")

    return {
        "ok": True,
        "name": name,
        "stdout": "\n".join(parts).strip() + "\n",
        "stderr": ("\n".join(stderr_all).strip() + "\n") if stderr_all else "",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def _cron_toggle(job_id: str, op: str) -> dict:
    if op not in {"enable", "disable"}:
        raise ValueError("invalid_op")
    argv = ["openclaw", "cron", op, "--id", job_id, "--timeout", "30000"]
    p = subprocess.run(argv, cwd=str(WORKSPACE), capture_output=True, text=True, timeout=12)
    if p.returncode != 0:
        raise RuntimeError((p.stderr or p.stdout or "cron_toggle_failed").strip())
    return {"ok": True, "id": job_id, "op": op, "stdout": (p.stdout or "").strip()}


def _cron_set_cron(job_id: str, expr: str, tz: str) -> dict:
    expr = (expr or "").strip()
    tz = (tz or "").strip()
    if not expr:
        raise ValueError("missing_expr")
    argv = ["openclaw", "cron", "edit", job_id, "--cron", expr, "--timeout", "30000"]
    if tz:
        argv.extend(["--tz", tz])
    p = subprocess.run(argv, cwd=str(WORKSPACE), capture_output=True, text=True, timeout=12)
    if p.returncode != 0:
        raise RuntimeError((p.stderr or p.stdout or "cron_set_failed").strip())
    return {"ok": True, "id": job_id, "op": "set_cron", "expr": expr, "tz": tz or None, "stdout": (p.stdout or "").strip()}


def _cron_set_every(job_id: str, every: str) -> dict:
    dur = _parse_duration_to_cli(every)
    argv = ["openclaw", "cron", "edit", job_id, "--every", dur, "--timeout", "30000"]
    p = subprocess.run(argv, cwd=str(WORKSPACE), capture_output=True, text=True, timeout=12)
    if p.returncode != 0:
        raise RuntimeError((p.stderr or p.stdout or "cron_set_failed").strip())
    return {"ok": True, "id": job_id, "op": "set_every", "every": dur, "stdout": (p.stdout or "").strip()}


def _cron_run(job_id: str) -> dict:
    argv = ["openclaw", "cron", "run", "--id", job_id, "--timeout", "30000"]
    p = subprocess.run(argv, cwd=str(WORKSPACE), capture_output=True, text=True, timeout=20)
    if p.returncode != 0:
        raise RuntimeError((p.stderr or p.stdout or "cron_run_failed").strip())
    return {"ok": True, "id": job_id, "op": "run", "stdout": (p.stdout or "").strip()}


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, content_type: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _required_token(self) -> str | None:
        # Optional shared-secret. Useful if you ever expose this behind a tunnel/reverse-proxy.
        tok = os.environ.get("TASK_DASHBOARD_TOKEN")
        if tok is None:
            return None
        tok = tok.strip()
        return tok or None

    def _token_ok(self) -> bool:
        required = self._required_token()
        if not required:
            return True

        # Accept either:
        # - Authorization: Bearer <token>
        # - X-OpenClaw-Token: <token>
        # - ?token=<token> (useful for quick manual access; avoid bookmarking if shared)
        authz = (self.headers.get("Authorization") or "").strip()
        if authz.lower().startswith("bearer ") and authz[7:].strip() == required:
            return True
        if (self.headers.get("X-OpenClaw-Token") or "").strip() == required:
            return True

        q = parse_qs(urlparse(self.path).query)
        if (q.get("token") or [""])[0] == required:
            return True
        return False

    def _mutations_enabled(self) -> bool:
        # To reduce footguns, we REQUIRE a token to mutate state or run commands.
        # (Even though we bind localhost.)
        return self._required_token() is not None

    def do_GET(self):  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path

        if not self._token_ok():
            self._send(401, b"unauthorized\n", "text/plain; charset=utf-8")
            return

        if path == "/" or path == "":
            self._send(200, INDEX_HTML.encode("utf-8"), "text/html; charset=utf-8")
            return

        if path == "/api/state":
            try:
                data = run_state_contract()
                # Add dashboard meta (non-sensitive)
                data.setdefault("dashboard", {})
                data["dashboard"]["mutations"] = "enabled" if self._mutations_enabled() else "disabled"
                data["dashboard"]["commands"] = ["health", "restart_openclaw_gateway"]

                body = json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
                self._send(200, body, "application/json; charset=utf-8")
            except Exception as e:
                body = json.dumps({"error": f"{type(e).__name__}: {e}"}).encode("utf-8")
                self._send(500, body, "application/json; charset=utf-8")
            return

        self._send(404, b"not found", "text/plain; charset=utf-8")

    def do_POST(self):  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path

        if path not in {"/api/task", "/api/cmd", "/api/cron", "/api/cron/run"}:
            self._send(404, b"not found", "text/plain; charset=utf-8")
            return

        # Mutations/commands: token is mandatory
        if not self._mutations_enabled():
            self._send(409, b"mutations disabled (set TASK_DASHBOARD_TOKEN)\n", "text/plain; charset=utf-8")
            return

        if not self._token_ok():
            self._send(401, b"unauthorized\n", "text/plain; charset=utf-8")
            return

        try:
            n = int(self.headers.get("Content-Length") or "0")
            raw = self.rfile.read(n)
            payload = json.loads(raw.decode("utf-8") or "{}")
        except Exception:
            self._send(400, b"bad json\n", "text/plain; charset=utf-8")
            return

        if path == "/api/cmd":
            try:
                name = str(payload.get("name") or "").strip()
                out = _run_allowlisted_cmd(name)
                self._send(200, json.dumps(out, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
            except ValueError:
                self._send(400, b"invalid cmd\n", "text/plain; charset=utf-8")
            except Exception as e:
                self._send(500, f"error: {type(e).__name__}: {e}\n".encode("utf-8"), "text/plain; charset=utf-8")
            return

        if path == "/api/cron/run":
            try:
                job_id = str(payload.get("id") or "").strip()
                if not job_id:
                    self._send(400, b"missing id\n", "text/plain; charset=utf-8")
                    return
                out = _cron_run(job_id)
                self._send(200, json.dumps(out, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
            except Exception as e:
                self._send(500, f"error: {type(e).__name__}: {e}\n".encode("utf-8"), "text/plain; charset=utf-8")
            return

        if path == "/api/cron":
            try:
                job_id = str(payload.get("id") or "").strip()
                op = str(payload.get("op") or "").strip()
                if not job_id or not op:
                    self._send(400, b"missing id/op\n", "text/plain; charset=utf-8")
                    return

                if op in {"enable", "disable"}:
                    out = _cron_toggle(job_id, op)
                elif op == "set_cron":
                    expr = str(payload.get("expr") or "").strip()
                    tz = str(payload.get("tz") or "").strip()
                    out = _cron_set_cron(job_id, expr, tz)
                elif op == "set_every":
                    every = str(payload.get("every") or "").strip()
                    out = _cron_set_every(job_id, every)
                else:
                    self._send(400, b"invalid op\n", "text/plain; charset=utf-8")
                    return

                self._send(200, json.dumps(out, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
            except ValueError as e:
                self._send(400, f"invalid: {e}\n".encode("utf-8"), "text/plain; charset=utf-8")
            except Exception as e:
                self._send(500, f"error: {type(e).__name__}: {e}\n".encode("utf-8"), "text/plain; charset=utf-8")
            return

        # /api/task
        try:
            task_id = int(payload.get("id"))
            status = str(payload.get("status") or "").strip()
            note = str(payload.get("note") or "").strip()
        except Exception:
            self._send(400, b"bad payload\n", "text/plain; charset=utf-8")
            return

        if status not in {"pending", "in-progress", "blocked", "stuck", "done"}:
            self._send(400, b"invalid status\n", "text/plain; charset=utf-8")
            return

        try:
            data = _load_tasks_json()
            tasks = data.get("master", {}).get("tasks", [])
            t = next((x for x in tasks if int(x.get("id")) == task_id), None)
            if not t:
                self._send(404, b"unknown task id\n", "text/plain; charset=utf-8")
                return

            t["status"] = status
            _save_tasks_json(data)

            note_path = None
            if note:
                note_path = _append_task_note(task_id, note)

            out = {
                "ok": True,
                "id": task_id,
                "status": status,
                "note_path": str(note_path) if note_path else None,
            }
            self._send(200, json.dumps(out).encode("utf-8"), "application/json; charset=utf-8")
        except Exception as e:
            self._send(500, f"error: {type(e).__name__}: {e}\n".encode("utf-8"), "text/plain; charset=utf-8")

    def log_message(self, fmt: str, *args):
        # Quiet by default; this runs a lot.
        return


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()

    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"task dashboard listening on http://{args.host}:{args.port}")
    httpd.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
