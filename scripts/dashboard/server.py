"""HTTP handler class, routing, and server startup."""
from __future__ import annotations

import html
import json
import os
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse, quote

from . import config as C
from . import queries as Q
from . import views as V
from . import actions as A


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

        if path in ("/", "/index.html", "/workstreams", "/tasks"):
            self._send(200, V.HTML.encode("utf-8"), "text/html; charset=utf-8")
            return
        m_task_short = re.match(r"^/tasks/(\d+)$", path)
        if m_task_short:
            task_id = int(m_task_short.group(1))
            active_tab = str((qs.get("tab") or ["overview"])[0]).strip().lower()
            if active_tab not in ("overview", "children", "sessions"):
                active_tab = "overview"
            payload = Q._build_task_detail_payload(task_id, tab=active_tab)
            if payload.get("ok") is not True:
                back = "/"
                body = (
                    "<!doctype html><html><head><meta charset='utf-8'><title>Task " +
                    html.escape(str(task_id)) +
                    "</title></head><body style='font-family:ui-sans-serif,system-ui;padding:20px'>"
                    "<a href='" + html.escape(back) + "'>← Back to dashboard</a> "
                    "<h2>Task " + html.escape(str(task_id)) + "</h2><p>" + html.escape(str(payload.get("error") or "not found")) + "</p>"
                    "</body></html>"
                ).encode("utf-8", errors="replace")
                self._send(404, body, "text/html; charset=utf-8")
                return

            from_q = (qs.get("from") or ["/"])[0]
            back_to = from_q.strip() or "/"
            body = V._render_task_detail_page(task_id, payload, back_to=back_to, active_tab=active_tab)
            self._send(200, body, "text/html; charset=utf-8")
            return
        # /sessions/<agent>/<sessionId> — multi-backend session viewer
        m_sess = re.match(r"^/sessions/([a-zA-Z0-9_-]+)/([a-fA-F0-9-]+)$", path)
        if m_sess:
            agent_id = m_sess.group(1)
            session_id = m_sess.group(2)
            sf = Q._resolve_session_file_multibackend(agent_id, session_id)
            if sf:
                redirect_url = "/api/session/view?sessionFile=" + quote(sf, safe="")
                self.send_response(302)
                self.send_header("Location", redirect_url)
                self.end_headers()
            else:
                body = (
                    "<!doctype html><html><head><meta charset='utf-8'><title>Session not found</title>"
                    "<style>body{font-family:ui-sans-serif,system-ui;padding:24px;color:#111827}</style></head><body>"
                    f"<h2>Session not found</h2>"
                    f"<p>Agent: <b>{html.escape(agent_id)}</b></p>"
                    f"<p>Session ID: <code>{html.escape(session_id)}</code></p>"
                    "<p>The session file could not be found via direct UUID match or session store lookup:</p><ul>"
                    f"<li>Direct: <code>~/.openclaw/agents/{html.escape(agent_id)}/sessions/{html.escape(session_id)}.jsonl</code></li>"
                    f"<li>Direct: <code>~/.claude/projects/...-{html.escape(agent_id)}/{html.escape(session_id)}.jsonl</code></li>"
                    f"<li>Store: scanned <code>sessions.json</code> for matching sessionId</li>"
                    "</ul>"
                    "<p class='muted' style='color:#6b7280'>This can happen if the agent run was killed before writing a session file, "
                    "or if the session was cleaned up.</p>"
                    "<a href='javascript:history.back()'>← Go back</a>"
                    "</body></html>"
                ).encode("utf-8", errors="replace")
                self._send(404, body, "text/html; charset=utf-8")
            return
        if path == "/app.js":
            body = C.APP_JS.read_bytes() if C.APP_JS.exists() else b"// missing app.js\n"
            self._send(200, body, "application/javascript; charset=utf-8")
            return
        if path in {"/snapshot-admin", "/snapshot-admin/", "/snapshot-admin/index.html", "/snapshot-link-registry-admin", "/snapshot-link-registry-admin/", "/snapshot-link-registry-admin/index.html"}:
            body = C.SNAPSHOT_ADMIN_HTML.read_bytes() if C.SNAPSHOT_ADMIN_HTML.exists() else b"missing snapshot-admin html\n"
            self._send(200, body, "text/html; charset=utf-8")
            return
        if path in {"/api/runs/latest", "/api/runs/latest.json"}:
            raw_limit = ((qs.get("limit") or ["20"])[0] or "20").strip()
            try:
                limit = int(raw_limit)
            except Exception:
                limit = 20
            limit = max(1, min(100, limit))

            raw_task = ((qs.get("taskId") or [""])[0] or "").strip()
            task_id: int | None = None
            if raw_task:
                try:
                    task_id = int(raw_task)
                except Exception:
                    self._json(400, {"error": "invalid taskId"})
                    return

            runs = Q._latest_runs(limit=limit, task_id=task_id)
            self._json(
                200,
                {
                    "ok": True,
                    "generatedAt": C.utcnow_iso(),
                    "limit": limit,
                    "taskId": task_id,
                    "count": len(runs),
                    "runs": runs,
                },
            )
            return
        if path in {"/api/worker-kicks/latest", "/api/worker-kicks/latest.json"}:
            raw_limit = ((qs.get("limit") or ["20"])[0] or "20").strip()
            try:
                limit = int(raw_limit)
            except Exception:
                limit = 20
            limit = max(1, min(200, limit))

            raw_task = ((qs.get("taskId") or [""])[0] or "").strip()
            task_id: int | None = None
            if raw_task:
                try:
                    task_id = int(raw_task)
                except Exception:
                    self._json(400, {"error": "invalid taskId"})
                    return

            kicks = Q._latest_worker_kicks(limit=limit, task_id=task_id)
            self._json(
                200,
                {
                    "ok": True,
                    "generatedAt": C.utcnow_iso(),
                    "limit": limit,
                    "taskId": task_id,
                    "count": len(kicks),
                    "kicks": kicks,
                },
            )
            return
        if path in {"/api/snapshot-link/resolve", "/api/snapshot-link/resolve.json"}:
            snapshot_id = ((qs.get("snapshotId") or [""])[0] or "").strip()
            futarchy_id = ((qs.get("futarchyId") or [""])[0] or "").strip()
            if not snapshot_id and not futarchy_id:
                self._json(400, {"ok": False, "error": "snapshotId_or_futarchyId_required"})
                return
            import subprocess
            cmd = [
                "python3",
                str(C.ROOT / "scripts/snapshot_link_resolver.py"),
            ]
            if snapshot_id:
                cmd.extend(["--snapshot-id", snapshot_id])
            if futarchy_id:
                cmd.extend(["--futarchy-id", futarchy_id])
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=8)
                if proc.returncode != 0:
                    self._json(502, {"ok": False, "error": "resolver_failed", "stderr": (proc.stderr or "")[:240]})
                    return
                payload = json.loads((proc.stdout or "{}").strip() or "{}")
                if not isinstance(payload, dict):
                    self._json(502, {"ok": False, "error": "invalid_resolver_payload"})
                    return

                # resolver owns telemetry persistence; API returns resolver payload verbatim
                self._json(200, payload)
                return
            except Exception as e:
                self._json(502, {"ok": False, "error": "resolver_exception", "detail": str(e)[:240]})
                return

        if path == "/api/healthz":
            has_state = C.STATE.exists() or (C._LAST_STATE_BYTES is not None)
            age_ms = int((time.time() - C._LAST_STATE_TS) * 1000) if C._LAST_STATE_TS else None
            self._json(
                200 if has_state else 503,
                {
                    "ok": has_state,
                    "stateAvailable": has_state,
                    "stateAgeMs": age_ms,
                },
            )
            return
        if path == "/api/models":
            # Serve agent archetype + model health data for the Models tab.
            try:
                oc_path = os.path.expanduser("~/.openclaw/openclaw.json")
                oc_data = json.loads(open(oc_path, encoding="utf-8").read()) if os.path.isfile(oc_path) else {}
                agents_list = oc_data.get("agents", {}).get("list", [])
                defaults = oc_data.get("agents", {}).get("defaults", {})
                providers = oc_data.get("models", {}).get("providers", {})

                # Read modelsStatus + modelHealth from cached state if available
                state_data, _, _ = Q._read_state_snapshot()
                models_status = {}
                model_health = {}
                model_skip_list = {}
                if state_data:
                    try:
                        parsed = json.loads(state_data) if isinstance(state_data, (str, bytes)) else state_data
                        models_status = parsed.get("modelsStatus", {})
                        model_health = parsed.get("modelHealth", {})
                        model_skip_list = parsed.get("modelSkipList", {})
                    except Exception:
                        pass

                # Load agent registry for roles/colors
                registry_path = C.ROOT / "agents" / "registry.json"
                registry = {}
                if registry_path.is_file():
                    registry = json.loads(registry_path.read_text(encoding="utf-8"))
                reg_by_id = {a["id"]: a for a in registry.get("agents", [])}

                archetypes = []
                seen_ids = set()
                for agent in agents_list:
                    model = agent.get("model", {})
                    aid = agent.get("id")
                    reg_agent = reg_by_id.get(aid, {})
                    seen_ids.add(aid)
                    archetypes.append({
                        "id": aid,
                        "default": agent.get("default", False),
                        "primary": model.get("primary"),
                        "fallbacks": model.get("fallbacks", []),
                        "subagents": agent.get("subagents"),
                        "thinkingDefault": defaults.get("thinkingDefault", "medium"),
                        "role": reg_agent.get("role"),
                        "color": reg_agent.get("color"),
                    })
                # Add registry agents not in openclaw.json (e.g. CEO before config update)
                for ra in registry.get("agents", []):
                    if ra["id"] not in seen_ids and ra.get("assignable"):
                        archetypes.append({
                            "id": ra["id"],
                            "role": ra.get("role"),
                            "color": ra.get("color"),
                        })

                provider_info = {}
                for name, cfg in providers.items():
                    provider_info[name] = {
                        "models": [m.get("id") for m in cfg.get("models", [])],
                        "baseUrl": cfg.get("baseUrl"),
                    }
                # Add built-in providers
                provider_info["claude-cli"] = {
                    "models": ["opus", "sonnet", "haiku"],
                    "baseUrl": "local-cli",
                    "command": defaults.get("cliBackends", {}).get("claude-cli", {}).get("command", "claude"),
                }
                provider_info["openai-codex"] = {
                    "models": ["gpt-5.3-codex-spark", "gpt-5.3-codex", "gpt-5.1-mini"],
                    "baseUrl": "oauth",
                }

                resp = {
                    "archetypes": archetypes,
                    "providers": provider_info,
                    "modelsStatus": models_status,
                    "modelHealth": model_health,
                    "modelSkipList": model_skip_list,
                    "aliases": defaults.get("models", {}),
                    "thinkingDefault": defaults.get("thinkingDefault", "medium"),
                }
                self._json(200, resp)
            except Exception as e:
                self._json(500, {"error": str(e)[:240]})
            return

        if path == "/api/comms":
            try:
                agents_dir = Path.home() / ".openclaw/agents"
                allow_path = C.ROOT / "credentials/telegram-allowFrom.json"
                pairing_path = C.ROOT / "credentials/telegram-pairing.json"
                directory_path = C.ROOT / "data/telegram-directory.json"

                # Load allowlist, pairings, directory
                allowlist_ids = []
                if allow_path.exists():
                    allowlist_ids = [str(x) for x in json.loads(allow_path.read_text()).get("allowFrom", [])]

                pending_pairings = []
                if pairing_path.exists():
                    pending_pairings = json.loads(pairing_path.read_text()).get("requests", [])

                directory, dir_groups, bot_accounts = {}, {}, {}
                if directory_path.exists():
                    dd = json.loads(directory_path.read_text())
                    directory = dd.get("contacts", {})
                    dir_groups = dd.get("groups", {})
                    bot_accounts = dd.get("botAccounts", {})

                dms, groups = [], []
                seen_user_ids = set()

                # Scan sessions from Telegram-bound agents
                telegram_agents = ["hermes", "ceo"]
                for agent_name in telegram_agents:
                    sess_file = agents_dir / agent_name / "sessions" / "sessions.json"
                    if not sess_file.exists():
                        continue
                    try:
                        sessions = json.loads(sess_file.read_text())
                    except Exception:
                        continue
                    agent_id_local = agent_name

                    for key, val in sessions.items():
                        if "telegram" not in key:
                            continue
                        if key.startswith("telegram:slash:"):
                            continue
                        if ":direct:@" in key:
                            continue

                        chat_type = val.get("chatType") or ""
                        session_file = val.get("sessionFile") or ""
                        updated_at = val.get("updatedAt") or 0
                        session_id_val = val.get("sessionId") or ""
                        origin = val.get("origin") or {}

                        msg_count, file_size, file_exists = 0, 0, False
                        if session_file:
                            sf = Path(session_file)
                            if sf.exists():
                                file_exists = True
                                file_size = sf.stat().st_size
                                try:
                                    with open(sf, "r") as f:
                                        msg_count = sum(1 for _ in f)
                                except Exception:
                                    pass

                        acct = origin.get("accountId", "default")
                        bot_info = bot_accounts.get(acct, {})
                        bot_label = bot_info.get("label", acct.title() if acct else "")

                        entry = {
                            "key": key,
                            "agentId": agent_id_local,
                            "sessionId": session_id_val,
                            "updatedAt": updated_at,
                            "sessionFile": session_file,
                            "sessionFileExists": file_exists,
                            "messageCount": msg_count,
                            "fileSize": file_size,
                            "accountId": acct,
                            "botLabel": bot_label,
                        }

                        if chat_type == "group":
                            group_id = val.get("groupId") or ""
                            dir_g = dir_groups.get(group_id, {})
                            entry["groupId"] = group_id
                            entry["displayName"] = dir_g.get("name") or val.get("displayName") or f"group:{group_id}"
                            entry["groupType"] = dir_g.get("type", "")
                            entry["subject"] = val.get("subject") or ""
                            groups.append(entry)
                        else:
                            user_id = key.split(":")[-1] if ":" in key else ""
                            seen_user_ids.add(user_id)
                            contact = directory.get(user_id, {})
                            entry["userId"] = user_id
                            entry["onAllowlist"] = user_id in allowlist_ids
                            entry["contactName"] = contact.get("name", "")
                            entry["contactRole"] = contact.get("role", "")
                            entry["contactRelation"] = contact.get("relation", "")
                            entry["username"] = contact.get("username", "")
                            for p in pending_pairings:
                                if str(p.get("id")) == user_id:
                                    meta = p.get("meta", {})
                                    if meta.get("username"):
                                        entry["username"] = meta["username"]
                                    if meta.get("firstName"):
                                        entry["firstName"] = meta["firstName"]
                                    entry["pendingPairing"] = {"code": p.get("code", ""), "createdAt": p.get("createdAt", "")}
                                    break
                            dms.append(entry)

                # Allowlisted users with no session
                for uid in allowlist_ids:
                    if uid in seen_user_ids:
                        continue
                    contact = directory.get(uid, {})
                    dms.append({
                        "key": "", "agentId": "", "userId": uid,
                        "sessionId": "", "updatedAt": 0,
                        "sessionFile": "", "sessionFileExists": False,
                        "messageCount": 0, "fileSize": 0,
                        "accountId": "", "botLabel": "",
                        "onAllowlist": True,
                        "contactName": contact.get("name", ""),
                        "contactRole": contact.get("role", ""),
                        "contactRelation": contact.get("relation", ""),
                        "username": contact.get("username", ""),
                        "pendingPairing": None,
                    })

                dms.sort(key=lambda x: x.get("updatedAt", 0), reverse=True)
                groups.sort(key=lambda x: x.get("updatedAt", 0), reverse=True)

                self._json(200, {
                    "ok": True,
                    "dms": dms,
                    "groups": groups,
                    "pendingPairings": pending_pairings,
                    "allowlist": allowlist_ids,
                    "directoryPath": str(directory_path),
                })
            except Exception as e:
                self._json(500, {"error": str(e)[:240]})
            return

        if path == "/api/incidents":
            sev = qs.get("severity", [None])[0]
            cat = qs.get("category", [None])[0]
            since = qs.get("since", [None])[0]
            resolved_raw = qs.get("resolved", [None])[0]
            resolved = {"true": True, "false": False}.get(resolved_raw) if resolved_raw else None
            lim = min(int(qs.get("limit", ["50"])[0]), 200)
            rows = Q._query_incidents(severity=sev, category=cat, since=since, resolved=resolved, limit=lim)
            self._json(200, {"ok": True, "incidents": rows, "count": len(rows)})
            return

        if path == "/api/incidents/stats":
            hours = int(qs.get("hours", ["24"])[0])
            stats = Q._incident_stats(hours=hours)
            self._json(200, {"ok": True, **stats})
            return

        if path == "/api/state.json":
            started_ts = time.time()
            data, degraded, fallback_reason = Q._read_state_snapshot()
            if not data:
                self._json(500, {"error": "state not found"})
                return
            meta = Q._state_meta(degraded=degraded, fallback_reason=fallback_reason, started_ts=started_ts)
            payload = Q._inject_state_meta(data, meta)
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
        if path == "/api/workflows":
            data, _, _ = Q._read_state_snapshot()
            if not data:
                self._json(500, {"error": "state not found"})
                return
            try:
                state = json.loads(data.decode("utf-8")) if isinstance(data, (bytes, bytearray)) else {}
            except Exception:
                self._json(500, {"error": "invalid state payload"})
                return
            payload = Q._build_workflows_payload(state if isinstance(state, dict) else {})
            self._json(200, payload)
            return
        if path in {"/api/workstreams", "/api/workstreams.json"}:
            data, degraded, fallback_reason = Q._read_state_snapshot()
            if not data:
                self._json(500, {"error": "state not found"})
                return
            try:
                state = json.loads(data.decode("utf-8")) if isinstance(data, (bytes, bytearray)) else {}
            except Exception:
                self._json(500, {"error": "invalid state payload"})
                return
            payload = Q._build_workstream_payload(state if isinstance(state, dict) else {})
            payload["degraded"] = bool(degraded)
            payload["fallbackReason"] = fallback_reason
            self._json(200, payload)
            return
        if path in {"/api/export", "/api/export.json"}:
            started_ts = time.time()
            data, degraded, fallback_reason = Q._read_state_snapshot()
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
            payload = Q.build_export_payload(state if isinstance(state, dict) else {}, mode=mode)
            payload["meta"] = Q._state_meta(degraded=degraded, fallback_reason=fallback_reason, started_ts=started_ts)
            self._json(200, payload)
            return
        if path == "/api/search":
            q = (qs.get("q") or [""])[0]
            self._json(200, Q.global_search(str(q), limit=40))
            return
        if path == "/api/task-outcomes":
            tid_raw = (qs.get("taskId") or [""])[0]
            win_raw = (qs.get("minutes") or ["60"])[0]
            try:
                tid = int(str(tid_raw))
            except Exception:
                self._json(400, {"error": "invalid taskId"})
                return
            try:
                mins = max(1, min(24*60, int(str(win_raw))))
            except Exception:
                mins = 60
            self._json(200, {"taskId": tid, "scoreboard": Q._task_outcome_scoreboard(tid, window_minutes=mins)})
            return
        if path == "/api/memory/status":
            self._json(200, Q.memory_status())
            return
        if path == "/api/memory/file":
            fpath = (qs.get("path") or [""])[0]
            if not fpath:
                self._json(400, {"error": "missing path parameter"})
                return
            result = Q.memory_file_read(str(fpath))
            code = 200 if "error" not in result else (403 if "denied" in str(result.get("error","")).lower() else 404)
            self._json(code, result)
            return
        if path == "/api/memory/search":
            q = (qs.get("q") or [""])[0]
            limit_raw = (qs.get("limit") or ["50"])[0]
            try:
                limit = max(1, min(200, int(str(limit_raw))))
            except Exception:
                limit = 50
            self._json(200, Q.memory_search(str(q), limit=limit))
            return
        if m_api_task := re.match(r"^/api/tasks/(\d+)$", path):
            task_id = int(m_api_task.group(1))
            payload = Q._build_task_detail_payload(task_id)
            if payload.get("ok") is not True:
                self._json(404, payload)
                return
            self._json(200, payload)
            return
        if path == "/api/session/view":
            session_key = str((qs.get("sessionKey") or [""])[0] or "").strip()
            session_file_q = str((qs.get("sessionFile") or [""])[0] or "").strip()
            if not session_key and not session_file_q:
                self._send(400, b"missing sessionKey/sessionFile", "text/plain; charset=utf-8")
                return
            body = (
                "<!doctype html><html><head><meta charset='utf-8'/>"
                "<title>Session tail</title>"
                "<style>body{font-family:ui-monospace,monospace;padding:12px} pre{white-space:pre-wrap;word-break:break-word;border:1px solid #ddd;border-radius:8px;padding:10px;background:#fafafa;min-height:60vh} .muted{color:#666}</style>"
                "</head><body>"
                f"<h3>Session: {session_key}</h3>"
                "<div class='muted'>Live tail (auto-refresh every 2s)</div>"
                "<div style='margin:8px 0'><button id='pauseBtn'>Pause</button> <button id='resumeBtn'>Resume</button> <button id='jumpBtn'>Jump to bottom</button> <button id='modeBtn'>Mode: Readable</button> <span id='meta' class='muted'></span></div>"
                "<pre id='out'>Loading...</pre>"
                "<details style='margin-top:8px'><summary>Raw JSONL</summary><pre id='raw' style='max-height:28vh; overflow:auto'></pre></details>"
                "<script>"
                f"const sessionKey={json.dumps(session_key)}; const sessionFile={json.dumps(session_file_q)}; let offset=0; let paused=false; let readable=true; let rawBuf=''; const out=document.getElementById('out'); const raw=document.getElementById('raw'); const meta=document.getElementById('meta');"
                "function pickText(obj){ try{ const m=obj.message||{}; const c=m.content; if(typeof c==='string') return c; if(Array.isArray(c)){ return c.map(x=> (x&&typeof x==='object' && typeof x.text==='string')?x.text:'').filter(Boolean).join(' ');} }catch(e){} return ''; }"
                "function render(){ const lines=rawBuf.split(/\\n/).filter(Boolean); if(!readable){ out.textContent=lines.join('\\n'); return;} const rows=[]; const clean=(s)=> (s==null?'':String(s)); const tsOf=(o)=>{ let ts=(o.timestamp||o.ts||o.createdAt||o.time||((o.message||{}).createdAt)||'').toString(); if(!ts&&o.createdAtMs){ try{ ts=new Date(Number(o.createdAtMs)).toISOString(); }catch(e){} } if(!ts&&o.updatedAtMs){ try{ ts=new Date(Number(o.updatedAtMs)).toISOString(); }catch(e){} } return ts; }; const pickPrompt=(a)=>{ if(!a||typeof a!=='object') return ''; return a.prompt||a.message||a.task||a.query||a.text||a.command||''; }; let firstUser=''; for(const ln of lines){ try{ const o=JSON.parse(ln); const ts=tsOf(o); const p=ts?ts+' | ':''; if(o.type==='message' && o.message){ const m=o.message; const role=(m.role||'').toString(); const content=Array.isArray(m.content)?m.content:[]; if(role==='assistant' || role==='user'){ const txt=clean(pickText(m)); if(role==='user' && !firstUser && txt) firstUser=txt; if(txt) rows.push(p+role+': '+txt); for(const c of content){ if(c&&c.type==='toolCall'){ const nm=(c.name||'tool'); const argsObj=(c.arguments&&typeof c.arguments==='object')?c.arguments:{}; rows.push(p+'assistant.toolCall: '+nm); rows.push(p+'  args: '+JSON.stringify(argsObj)); const prm=pickPrompt(argsObj); if(prm) rows.push(p+'  prompt: '+clean(prm)); } } continue; } if(role==='toolResult'){ const name=(m.toolName||'tool'); const d=(m.details||{}); const code=(d.exitCode!=null)?(' exit='+d.exitCode):''; const err=(m.isError?' ERROR':''); const agg=clean(d.aggregated||pickText(m)||''); rows.push(p+'toolResult: '+name+code+err); if(agg) rows.push(p+'  output: '+agg); if(m.content&&Array.isArray(m.content)){ const full=m.content.filter(x=>x&&x.type==='text').map(x=>clean(x.text)).filter(Boolean).join('\\n'); if(full) rows.push(p+'  full_text: '+full); } continue; } const txt=clean(pickText(m)); if(txt) rows.push(p+role+': '+txt); continue; } const kind=(o.type||'event').toString(); if(kind==='thinking_level_change'){ rows.push(p+'thinking: level='+String(o.thinkingLevel||'')+' id='+String(o.id||'')); continue; } const txt=clean(o.text||o.summary||''); if(txt) rows.push(p+kind+': '+txt); }catch(e){ rows.push('parse_error: '+e.message); } } if(firstUser){ rows.unshift('initial_context: '+firstUser); } out.textContent=rows.join('\\n')||'No readable events yet'; raw.textContent=lines.join('\\n'); }"
                "document.getElementById('pauseBtn').onclick=()=>{paused=true}; document.getElementById('resumeBtn').onclick=()=>{paused=false; tick()}; document.getElementById('jumpBtn').onclick=()=>{window.scrollTo(0,document.body.scrollHeight)}; document.getElementById('modeBtn').onclick=()=>{readable=!readable; document.getElementById('modeBtn').textContent='Mode: '+(readable?'Readable':'Raw'); render();};"
                "async function tick(){ if(paused) return; try{ const nearBottom=(window.innerHeight + window.scrollY) >= (document.body.offsetHeight - 80); const q=sessionFile?('sessionFile='+encodeURIComponent(sessionFile)):('sessionKey='+encodeURIComponent(sessionKey)); const r=await fetch('/api/session/tail?'+q+'&offset='+offset+'&limit=131072',{cache:'no-store'}); const j=await r.json(); if(!r.ok){ meta.textContent=' error: '+(j.error||r.status); setTimeout(tick,2000); return;} if(j.chunk){ rawBuf += j.chunk; render(); if(nearBottom){ window.scrollTo(0,document.body.scrollHeight); } } offset = Number(j.nextOffset||offset); meta.textContent=' offset='+offset+' file='+String(j.fileSize||0)+' updatedAt='+String(j.updatedAt||'n/a')+' mode=full'; }catch(e){ meta.textContent=' fetch error'; } setTimeout(tick,2000);}"
                "tick();"
                "</script></body></html>"
            ).encode("utf-8", errors="replace")
            self._send(200, body, "text/html; charset=utf-8")
            return
        if path == "/api/session/tail":
            session_key = str((qs.get("sessionKey") or [""])[0] or "").strip()
            session_file_q = str((qs.get("sessionFile") or [""])[0] or "").strip()
            if not session_key and not session_file_q:
                self._json(400, {"error": "missing sessionKey/sessionFile"})
                return
            try:
                offset = int((qs.get("offset") or ["0"])[0] or "0")
            except Exception:
                offset = 0
            try:
                limit = int((qs.get("limit") or ["65536"])[0] or "65536")
            except Exception:
                limit = 65536
            offset = max(0, offset)
            limit = max(1024, min(limit, 512000))

            session_file = None
            if session_file_q:
                cand = Path(session_file_q)
                # allowlist: session jsonl files under ~/.openclaw/agents/ or ~/.claude/projects/
                if cand.suffix == '.jsonl' and Q._is_allowed_session_path(str(cand)):
                    session_file = str(cand)
            if not session_file:
                data, _, _ = Q._read_state_snapshot()
                if not data:
                    self._json(500, {"error": "state not found"})
                    return
                try:
                    state = json.loads(data.decode("utf-8")) if isinstance(data, (bytes, bytearray)) else {}
                except Exception:
                    state = {}
                sessions = ((state.get("sessions") or {}).get("agents") or {}) if isinstance(state, dict) else {}
                for _, info in sessions.items():
                    items = info.get("items") if isinstance(info, dict) else None
                    if not isinstance(items, list):
                        continue
                    for it in items:
                        if not isinstance(it, dict):
                            continue
                        if str(it.get("sessionKey") or "") == session_key:
                            session_file = str(it.get("sessionFile") or "").strip() or None
                            break
                    if session_file:
                        break
            if not session_file:
                self._json(404, {"error": "session not found"})
                return
            p = Path(session_file)
            if not p.exists():
                self._json(404, {"error": "session file missing"})
                return
            try:
                size = p.stat().st_size
                if offset > size:
                    offset = size
                with p.open("rb") as f:
                    f.seek(offset)
                    blob = f.read(limit)
                chunk = blob.decode("utf-8", errors="replace")
                self._json(200, {"ok": True, "chunk": chunk, "nextOffset": offset + len(blob), "fileSize": size, "updatedAt": C.utcnow_iso()})
                return
            except Exception:
                self._json(500, {"error": "failed to read tail"})
                return
        self._send(404, b"not found", "text/plain; charset=utf-8")

    def do_POST(self):  # noqa: N802
        path = self.path.split("?", 1)[0]

        # ── Model skip toggle (auth-gate protected, no DASH_TOKEN needed) ──
        if path == "/api/models/skip":
            try:
                length = int(self.headers.get("Content-Length") or "0")
                raw = self.rfile.read(length) if length > 0 else b"{}"
                body = json.loads(raw.decode("utf-8"))
                model_id = str(body.get("model", "")).strip()
                skip = bool(body.get("skip", True))
                reason = str(body.get("reason", "manual")).strip()
                if not model_id:
                    self._json(400, {"error": "model required"})
                    return
                skip_path = C.ROOT / "data" / "model-skip-list.json"
                skip_data: dict = {}
                if skip_path.is_file():
                    try:
                        skip_data = json.loads(skip_path.read_text(encoding="utf-8"))
                    except Exception:
                        pass
                skipped = skip_data.setdefault("skipped", {})
                if skip:
                    skipped[model_id] = {
                        "skippedAt": C.utcnow_iso(),
                        "reason": reason,
                    }
                else:
                    skipped.pop(model_id, None)
                skip_path.parent.mkdir(parents=True, exist_ok=True)
                skip_path.write_text(json.dumps(skip_data, indent=2) + "\n", encoding="utf-8")
                self._json(200, {"ok": True, "skipped": skipped})
            except Exception as exc:
                self._json(500, {"error": str(exc)[:240]})
            return

        if not self._require_token():
            self._json(401, {"error": "unauthorized"})
            return

        # ── Memory reindex endpoint ──
        if path == "/api/memory/reindex":
            try:
                result = Q.memory_status()
                self._json(200, result)
            except Exception as exc:
                self._json(500, {"error": str(exc)})
            return

        m_status = re.match(r"^/api/task/(\d+)/status$", path)
        m_note = re.match(r"^/api/task/(\d+)/note$", path)
        m_respawn = re.match(r"^/api/task/(\d+)/respawn$", path)
        m_tag = re.match(r"^/api/session/tag$", path)
        if not (m_status or m_note or m_respawn or m_tag):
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
        now = C.utcnow_iso()

        if m_tag:
            session_key = str((body.get("sessionKey") or "")).strip()
            tag_raw = body.get("tag")
            if not session_key:
                self._json(400, {"error": "sessionKey required"})
                return

            tags_obj = Q.load_session_tags()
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

            A.save_session_tags(tags_obj)
            A.append_event(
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

        task_id = int((m_status or m_note or m_respawn).group(1))

        # Mutations are small; we keep it simple but safe: backup + atomic write.
        obj = Q.load_tasks()
        task = Q.find_task(obj, task_id)
        if not task:
            self._json(404, {"error": f"task {task_id} not found"})
            return

        A.backup_file(C.TASKMASTER)

        if m_status:
            status = (body.get("status") or "").strip()
            if status not in C.ALLOWED_STATUS:
                self._json(400, {"error": "invalid status"})
                return
            old = task.get("status", "pending")

            # Phase 4 gate: pending -> in-progress requires an active lane claim.
            if old == "pending" and status == "in-progress":
                if not Q._lane_claim_active_for_task(task_id):
                    self._json(
                        409,
                        {
                            "error": "session_claim_missing",
                            "reasonCode": "session_claim_missing",
                            "message": "Cannot move to in-progress without active lane claim/lease.",
                        },
                    )
                    return

            # Phase 4 gate: review-before-done by default.
            force_done = bool(body.get("forceDone") or body.get("force_done"))
            if status == "done" and old != "review" and not force_done:
                self._json(
                    409,
                    {
                        "error": "review_required_before_done",
                        "reasonCode": "review_required_before_done",
                        "message": "Move task to review before done (or set forceDone=true with reason).",
                    },
                )
                return

            task["status"] = status
            if status in {"blocked", "done", "backlog"}:
                Q._release_lane_for_task(task_id)

            now_ms = C.utcnow_ms()
            task["updatedAtMs"] = now_ms
            if old == "pending" and status == "in-progress" and task.get("startedAtMs") is None:
                task["startedAtMs"] = now_ms
            if status == "done":
                if task.get("completedAtMs") is None:
                    task["completedAtMs"] = now_ms
                if task.get("startedAtMs") is None:
                    task["startedAtMs"] = now_ms

            # Persist stable task metadata for UI even if TASK_LOG is trimmed.
            meta = Q.load_task_meta()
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
            A.save_task_meta(meta)

            A.save_tasks(obj)
            A.run_sync()
            extra = ""
            if status == "done" and old != "review" and force_done:
                reason = str(body.get("reasonCode") or body.get("reason") or "force_done_override").strip()
                extra = f" | reasonCode={reason}"
            A.append_task_log(f"- {now} UTC | source: dashboard | task: T{task_id} | action: status change | from: {old} | to: {status} | by: {who}{extra}")
            A.append_event({"ts": now, "kind": "status", "task": f"T{task_id}", "from": old, "to": status, "by": who, "source": "dashboard", "sourceType": "human", "reasonCode": (str(body.get("reasonCode") or "").strip() or None)})
            A._append_structured_transition(task_id=task_id, status=status, old_status=old, who=who, reason_code=(str(body.get("reasonCode") or "").strip() or None))
            self._json(200, {"ok": True, "taskId": task_id, "from": old, "to": status})
            return

        if m_note:
            note = (body.get("note") or "").strip()
            if not note:
                self._json(400, {"error": "note empty"})
                return

            A.append_task_log(f"- {now} UTC | source: dashboard | task: T{task_id} | action: note | by: {who} | note={note}")
            A.append_event({
                "ts": now,
                "kind": "note",
                "task": f"T{task_id}",
                "note": note,
                "by": who,
                "source": "dashboard",
                "sourceType": "human",
            })
            self._json(200, {"ok": True, "taskId": task_id})
            return

        if m_respawn:
            old_status = str(task.get("status") or "pending")
            now_ms = C.utcnow_ms()

            if old_status != "pending":
                task["status"] = "pending"
            task["updatedAtMs"] = now_ms
            if task.get("startedAtMs") is not None:
                task["startedAtMs"] = task.get("startedAtMs")
            if old_status == "done":
                task["completedAtMs"] = task.get("completedAtMs")

            meta = Q.load_task_meta()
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
            A.save_task_meta(meta)

            A.save_tasks(obj)
            A.run_sync()
            note = str(body.get("note") or "").strip()
            note_tail = f" | note={note}" if note else ""
            A.append_task_log(f"- {now} UTC | source: dashboard | task: T{task_id} | action: respawn | from: {old_status} | to: pending{note_tail} | by: {who}")
            A.append_event({
                "ts": now,
                "kind": "respawn",
                "task": f"T{task_id}",
                "from": old_status,
                "to": "pending",
                "note": note,
                "by": who,
                "source": "dashboard",
                "sourceType": "human",
            })
            self._json(200, {"ok": True, "taskId": task_id, "from": old_status, "to": "pending"})
            return


def main() -> None:
    host = os.environ.get("DASH_BIND", "127.0.0.1")
    try:
        port = int(os.environ.get("DASH_PORT", "3000"))
    except Exception:
        port = -1
    A.validate_startup_or_exit(host=host, port=port)
    httpd = ThreadingHTTPServer((host, port), Handler)
    print(f"listening on http://{host}:{port}")
    export_thread = threading.Thread(target=A._periodic_export_loop, daemon=True)
    export_thread.start()
    print("Background export thread started (30s interval)", flush=True)
    httpd.serve_forever()
