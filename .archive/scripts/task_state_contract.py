#!/usr/bin/env python3
"""Task/service state contract for local dashboard.

Outputs a single JSON document that merges:
- Taskmaster tasks + metadata
- Key runtime health for local services (systemd --user)
- Recent signal for WhatsApp pipeline (inbox/db/followups)
- Lightweight host probes (disk/mem/load + OpenClaw gateway status)

This is intentionally read-only and safe to run frequently.

Usage:
  scripts/task_state_contract.py [--pretty]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

WORKSPACE = Path(__file__).resolve().parents[1]
TASKS_JSON = WORKSPACE / ".taskmaster" / "tasks" / "tasks.json"
TASK_LOG = WORKSPACE / "TASK_LOG.md"
INCIDENTS_MD = WORKSPACE / "5WHY.md"
RECURRENCE_STATE = WORKSPACE / "data" / "recurrence" / "signatures.json"

DASH_EVENTS = WORKSPACE / "data" / "task-dashboard" / "events.jsonl"
TASK_META = WORKSPACE / "data" / "task-dashboard" / "task_meta.json"
ACTIVITY_LIMIT_DEFAULT = 200

WA_DB = WORKSPACE / "data" / "whatsapp" / "whatsapp.db"
WA_INBOX = WORKSPACE / "data" / "whatsapp" / "inbox.jsonl"
WA_INGEST_STATE = WORKSPACE / "data" / "whatsapp" / "ingest_state.json"

SYSTEMD_USER_SERVICES = [
    "whatsapp-personal-listener.service",
    "codex-telegram-bot.service",
    "claude-telegram-bot.service",
]

# Best-effort: surface cron-based notifications/reminders (e.g., WhatsApp digest).
# Uses the OpenClaw CLI talking to the local gateway.
CRON_LIST_TIMEOUT_S = 8
CRON_RUNS_LIMIT = 3
CRON_RUNS_TIMEOUT_S = 8


def cron_runs(job_id: str, limit: int = CRON_RUNS_LIMIT) -> dict:
    """Best-effort: fetch recent cron run history for a job."""

    try:
        code, out, err = run(
            [
                "openclaw",
                "cron",
                "runs",
                "--id",
                job_id,
                "--limit",
                str(limit),
                "--timeout",
                str(CRON_RUNS_TIMEOUT_S * 1000),
            ],
            timeout=CRON_RUNS_TIMEOUT_S,
        )
        if code != 0:
            return {"ok": False, "error": "cron_runs_failed", "returncode": code, "stderr": err}
        data = json.loads(out or "{}")
        entries = data.get("entries") or []
        # Reduce fields to keep payload small/safe.
        slim = []
        for e in entries:
            slim.append(
                {
                    "ts": e.get("ts"),
                    "status": e.get("status"),
                    "runAtMs": e.get("runAtMs"),
                    "durationMs": e.get("durationMs"),
                    "nextRunAtMs": e.get("nextRunAtMs"),
                    "sessionKey": e.get("sessionKey"),
                }
            )
        return {"ok": True, "entries": slim}
    except FileNotFoundError:
        return {"ok": False, "error": "openclaw_cli_missing"}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def run(cmd: list[str], timeout: int = 8) -> tuple[int, str, str]:
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return p.returncode, p.stdout.strip(), p.stderr.strip()


def systemd_user_service_status(name: str) -> Dict[str, Any]:
    # Avoid raising if systemd user session isn't available; return best-effort.
    info: Dict[str, Any] = {"name": name}
    try:
        code, out, err = run(
            [
                "systemctl",
                "--user",
                "show",
                name,
                "--no-page",
                "--property=ActiveState,SubState,ExecMainPID,Result,UnitFileState",
            ],
            timeout=6,
        )
        info["ok"] = code == 0
        info["raw"] = out if out else err
        for line in out.splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                info[k] = v
    except Exception as e:
        info["ok"] = False
        info["error"] = f"{type(e).__name__}: {e}"
    return info


def cron_jobs() -> Dict[str, Any]:
    """Return best-effort cron job list for the dashboard.

    We intentionally do not call the HTTP API directly here; we rely on the
    `openclaw` CLI so auth/url resolution stays consistent with the host.
    """

    try:
        code, out, err = run(
            ["openclaw", "cron", "list", "--json", "--all", "--timeout", str(CRON_LIST_TIMEOUT_S * 1000)],
            timeout=CRON_LIST_TIMEOUT_S,
        )
        if code != 0:
            return {
                "ok": False,
                "error": "cron_list_failed",
                "returncode": code,
                "stderr": err,
            }
        data = json.loads(out)
        jobs = data.get("jobs") or []

        # Normalize / reduce payload for safe UI usage.
        items = []
        for j in jobs:
            state = j.get("state") or {}
            items.append(
                {
                    "id": j.get("id"),
                    "name": j.get("name"),
                    "enabled": bool(j.get("enabled")),
                    "agentId": j.get("agentId"),
                    "sessionTarget": j.get("sessionTarget"),
                    "schedule": j.get("schedule"),
                    "delivery": j.get("delivery"),
                    "lastRunAtMs": state.get("lastRunAtMs"),
                    "lastStatus": state.get("lastStatus"),
                    "nextRunAtMs": state.get("nextRunAtMs"),
                    "lastDurationMs": state.get("lastDurationMs"),
                    "consecutiveErrors": state.get("consecutiveErrors"),
                }
            )

        enabled = [x for x in items if x.get("enabled")]
        enabled.sort(key=lambda x: (x.get("nextRunAtMs") is None, x.get("nextRunAtMs") or 0))

        # Add best-effort recent run history (for UI "last notifications sent").
        # Keep this bounded to avoid slowing down the dashboard.
        for x in enabled[:15]:
            jid = x.get("id")
            if jid:
                x["recentRuns"] = cron_runs(str(jid), limit=CRON_RUNS_LIMIT)

        return {
            "ok": True,
            "count": len(items),
            "enabled_count": len(enabled),
            "enabled": enabled,
        }
    except FileNotFoundError:
        return {"ok": False, "error": "openclaw_cli_missing"}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def file_mtime_iso(p: Path) -> Optional[str]:
    if not p.exists():
        return None
    return datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc).isoformat().replace("+00:00", "Z")


def read_json(p: Path) -> Optional[Any]:
    if not p.exists():
        return None
    return json.loads(p.read_text())


def _tail_lines(p: Path, max_lines: int) -> list[str]:
    """Return last max_lines of a text file (best-effort).

    Keeps implementation dependency-free and good enough for dashboard usage.
    """

    try:
        lines = p.read_text(errors="ignore").splitlines()
        return lines[-max_lines:]
    except Exception:
        return []


def activity_feed(limit: int = ACTIVITY_LIMIT_DEFAULT) -> Dict[str, Any]:
    """Build a small activity feed for the dashboard.

    Sources:
    - TASK_LOG.md structured lines
    - data/task-dashboard/events.jsonl (if present)

    Output is intentionally slim + safe: no secrets, bounded length.
    """

    items: list[Dict[str, Any]] = []

    # 1) TASK_LOG tail (newest-first)
    for line in reversed(_tail_lines(TASK_LOG, max_lines=limit)):
        # Format (mostly):
        # 2026-02-15T18:03:19Z | T189 | action | evidence | status=... | blocker=... | next=...
        if "|" not in line or "T" not in line:
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) < 3:
            continue
        ts = parts[0]
        task_tok = parts[1]
        if not task_tok.startswith("T"):
            continue
        try:
            task_id = int(task_tok[1:])
        except Exception:
            task_id = None
        action = parts[2] if len(parts) > 2 else ""
        evidence = parts[3] if len(parts) > 3 else ""
        # parse trailing key=val segments if present
        meta = {}
        for p in parts[4:]:
            if "=" in p:
                k, v = p.split("=", 1)
                meta[k.strip()] = v.strip()
        items.append(
            {
                "ts": ts,
                "source": "task_log",
                "taskId": task_id,
                "action": action,
                "evidence": evidence,
                "status": meta.get("status"),
                "blocker": meta.get("blocker"),
                "next": meta.get("next"),
                "raw": line[:4000],
            }
        )
        if len(items) >= limit:
            break

    # 2) Dashboard events jsonl (already bounded on-disk; still tail)
    if DASH_EVENTS.exists():
        for line in reversed(_tail_lines(DASH_EVENTS, max_lines=limit)):
            line = line.strip()
            if not line:
                continue
            try:
                ev = json.loads(line)
                items.append(
                    {
                        "ts": ev.get("ts") or ev.get("time") or ev.get("generated_at"),
                        "source": "dashboard_event",
                        "kind": ev.get("kind"),
                        "taskId": ev.get("taskId") or ev.get("task_id"),
                        "message": ev.get("message") or ev.get("msg") or ev.get("note"),
                        "raw": ev,
                    }
                )
            except Exception:
                continue
            if len(items) >= limit * 2:
                break

    # Sort descending by ts (ISO8601 lex sort works for Z timestamps)
    try:
        items.sort(key=lambda x: (x.get("ts") is None, x.get("ts") or ""), reverse=True)
    except Exception:
        pass

    return {
        "ok": True,
        "limit": limit,
        "task_log_path": str(TASK_LOG),
        "dash_events_path": str(DASH_EVENTS),
        "items": items[:limit],
    }


INCIDENT_ID_RE = re.compile(r"^## Incident (\d{4}-\d{2}-\d{2}-\d{2}):\s*(.+)$", re.M)


def load_recurrence_state() -> Dict[str, Any]:
    if not RECURRENCE_STATE.exists():
        return {"ok": True, "path": str(RECURRENCE_STATE), "components": {}, "missing": True}
    try:
        return {"ok": True, "path": str(RECURRENCE_STATE), **json.loads(RECURRENCE_STATE.read_text())}
    except Exception as e:
        return {"ok": False, "path": str(RECURRENCE_STATE), "error": f"{type(e).__name__}: {e}"}


def parse_incidents(md_text: str, recurrence: Dict[str, Any]) -> list[Dict[str, Any]]:
    """Parse 5WHY.md incidents into a small JSON list for the dashboard.

    Best-effort / heuristic: 5WHY.md currently mixes legacy incidents + template-based incidents.

    We surface what we can reliably extract:
    - id + title
    - linked Taskmaster task ids (e.g. T29)
    - owner/deadline
    - whether verification metrics are present
    - best-effort recurrence signature -> last seen timestamp
    - best-effort lifecycle state if explicitly present as `State: <open|mitigated|verified|closed>`
    """

    # Precompute last recurrence per signature (string match), best-effort.
    sig_last: Dict[str, str] = {}
    comps = (recurrence or {}).get("components") or {}
    for _comp_name, comp in comps.items():
        for ev in (comp.get("history") or []):
            sig = ev.get("signature")
            ts = ev.get("ts")
            if not sig or not ts:
                continue
            if sig not in sig_last or ts > sig_last[sig]:
                sig_last[sig] = ts

    incidents = []
    matches = list(INCIDENT_ID_RE.finditer(md_text))
    for i, m in enumerate(matches):
        incident_id = m.group(1)
        title = (m.group(2) or "").strip()
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(md_text)
        block = md_text[start:end]

        linked_tasks = sorted({int(x) for x in re.findall(r"\bT(\d{1,4})\b", block)})

        owner = None
        deadline = None
        owner_m = re.search(r"\bOwner:\s*(.+)", block)
        if owner_m:
            owner = owner_m.group(1).strip()
        deadline_m = re.search(r"\bDeadline:\s*(.+)", block)
        if deadline_m:
            deadline = deadline_m.group(1).strip()

        # Optional lifecycle state (will be standardized in T44).
        state = None
        state_m = re.search(r"^\s*(?:State|Status):\s*(open|mitigated|verified|closed)\s*$", block, re.I | re.M)
        if state_m:
            state = state_m.group(1).lower()

        metrics_defined = bool(re.search(r"^## Verification metrics\b", block, re.M) or re.search(r"^### Verification\b", block, re.M))

        signatures = []
        for sm in re.finditer(r"`([^`]{3,120})`", block):
            val = sm.group(1)
            if "signature" in val.lower() or val.startswith("rate_limited:"):
                signatures.append(val)
        # Also pick common phrasing:
        for sm in re.finditer(r"signature=([\w:\-./]+)", block):
            signatures.append(sm.group(1))
        signatures = sorted(set(signatures))[:10]

        last_recurrence = None
        for s in signatures:
            if s in sig_last:
                last_recurrence = sig_last[s]
                break

        incidents.append(
            {
                "id": incident_id,
                "title": title,
                "linkedTasks": linked_tasks,
                "owner": owner,
                "deadline": deadline,
                "state": state,
                "metricsDefined": metrics_defined,
                "signatures": signatures,
                "lastRecurrence": last_recurrence,
            }
        )

    # Sort most recent first by id prefix.
    incidents.sort(key=lambda x: x.get("id"), reverse=True)
    return incidents


def incidents_summary() -> Dict[str, Any]:
    if not INCIDENTS_MD.exists():
        return {"ok": False, "error": "missing_5why", "path": str(INCIDENTS_MD)}

    try:
        md = INCIDENTS_MD.read_text(encoding="utf-8", errors="replace")
        rec = load_recurrence_state()
        items = parse_incidents(md, rec if rec.get("ok") else {})
        return {
            "ok": True,
            "path": str(INCIDENTS_MD),
            "mtime": file_mtime_iso(INCIDENTS_MD),
            "count": len(items),
            "items": items,
            "recurrence": rec,
        }
    except Exception as e:
        return {"ok": False, "path": str(INCIDENTS_MD), "error": f"{type(e).__name__}: {e}"}


def wa_db_counts(db_path: Path) -> Dict[str, Any]:
    if not db_path.exists():
        return {"ok": False, "error": "db_missing"}
    try:
        con = sqlite3.connect(str(db_path))
        cur = con.cursor()
        out: Dict[str, Any] = {"ok": True}
        for table in ["contacts", "threads", "messages", "followups", "thread_summaries"]:
            try:
                (n,) = cur.execute(f"select count(*) from {table}").fetchone()
                out[f"count_{table}"] = n
            except sqlite3.Error as e:
                out[f"count_{table}"] = None
                out[f"error_{table}"] = str(e)
        con.close()
        return out
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def load_tasks() -> Dict[str, Any]:
    return json.loads(TASKS_JSON.read_text())


def _parse_iso_z_to_epoch_ms(ts: str) -> Optional[int]:
    ts = (ts or "").strip()
    if not ts:
        return None
    try:
        # Accept e.g. 2026-02-15T21:33:48Z
        if ts.endswith("Z"):
            ts = ts[:-1] + "+00:00"
        dt = datetime.fromisoformat(ts)
        return int(dt.timestamp() * 1000)
    except Exception:
        return None


def enrich_tasks_with_task_meta(tasks: list[Dict[str, Any]]) -> None:
    """Overlay per-task metadata from data/task-dashboard/task_meta.json.

    This file is written by the dashboard server on mutations so we can show
    stable Added/Started/Updated even if TASK_LOG is trimmed/rotated.

    We only fill missing fields; we never override explicit Taskmaster fields.
    """

    meta = read_json(TASK_META)
    if not isinstance(meta, dict):
        return

    for t in tasks:
        try:
            tid = int(t.get("id"))
        except Exception:
            continue
        m = meta.get(str(tid)) or meta.get(tid)
        if not isinstance(m, dict):
            continue
        for k in ("createdAtMs", "startedAtMs", "updatedAtMs", "completedAtMs"):
            if t.get(k) is None and m.get(k) is not None:
                t[k] = m.get(k)


def enrich_tasks_with_log_meta(
    tasks: list[Dict[str, Any]],
    *,
    now_ms: Optional[int] = None,
    max_lines: int = 20000,
    no_recent_log_after_sec: int = 30 * 60,
) -> None:
    """Best-effort: derive per-task createdAt/startedAt/updatedAt + log recency from TASK_LOG.

    Derived fields:
    - createdAtMs: earliest TASK_LOG timestamp mentioning T{id}
    - updatedAtMs: latest TASK_LOG timestamp mentioning T{id}
    - taskLogLastAtMs: latest TASK_LOG timestamp mentioning T{id}
    - taskLogAgeSec: (now - taskLogLastAtMs) in seconds
    - noRecentTaskLog: True for in-progress tasks whose last log is missing or too old

    We only *fill missing fields* for created/started/updated; derived recency fields
    are always best-effort annotations.

    Keeps work bounded via max_lines.
    """

    if not TASK_LOG.exists():
        return

    # Build quick index for ids we care about.
    ids = set()
    for t in tasks:
        try:
            ids.add(int(t.get("id")))
        except Exception:
            pass

    if not ids:
        return

    if now_ms is None:
        now_ms = int(time.time() * 1000)

    # Parse TASK_LOG in one pass (tail-bounded).
    first: Dict[int, int] = {}
    last: Dict[int, int] = {}

    lines = _tail_lines(TASK_LOG, max_lines=max_lines)
    for line in lines:
        if "|" not in line:
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) < 2:
            continue
        ts_iso = parts[0]
        tok = parts[1]
        if not tok.startswith("T"):
            continue
        try:
            tid = int(tok[1:])
        except Exception:
            continue
        if tid not in ids:
            continue
        ts_ms = _parse_iso_z_to_epoch_ms(ts_iso)
        if ts_ms is None:
            continue
        if tid not in first or ts_ms < first[tid]:
            first[tid] = ts_ms
        if tid not in last or ts_ms > last[tid]:
            last[tid] = ts_ms

    # Fill missing metadata + attach recency annotations.
    for t in tasks:
        try:
            tid = int(t.get("id"))
        except Exception:
            continue

        if t.get("createdAtMs") is None and tid in first:
            t["createdAtMs"] = first[tid]

        if t.get("updatedAtMs") is None and tid in last:
            t["updatedAtMs"] = last[tid]

        # If it has no startedAtMs but we saw it in logs and it's no longer pending,
        # treat firstSeen as startedAtMs (best-effort).
        if t.get("startedAtMs") is None and tid in first and t.get("status") in {"in-progress", "blocked", "stuck", "done"}:
            t["startedAtMs"] = first[tid]

        last_ms = last.get(tid)
        t["taskLogLastAtMs"] = last_ms
        if last_ms is not None:
            t["taskLogAgeSec"] = int(max(0, (now_ms - last_ms) / 1000))
        else:
            t["taskLogAgeSec"] = None

        # Highlight tasks that look abandoned: in-progress but no recent TASK_LOG.
        if (t.get("status") == "in-progress"):
            age = t.get("taskLogAgeSec")
            t["noRecentTaskLog"] = (age is None) or (age > int(no_recent_log_after_sec))
        else:
            t["noRecentTaskLog"] = False


def _read_meminfo_kb() -> Dict[str, Optional[int]]:
    """Parse /proc/meminfo into a small, stable subset (kB)."""

    out: Dict[str, Optional[int]] = {
        "MemTotal_kB": None,
        "MemAvailable_kB": None,
        "SwapTotal_kB": None,
        "SwapFree_kB": None,
    }
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            for line in f:
                if ":" not in line:
                    continue
                k, rest = line.split(":", 1)
                k = k.strip()
                if k not in out:
                    continue
                # typical: "12345 kB"
                parts = rest.strip().split()
                if parts and parts[0].isdigit():
                    out[k + "_kB" if not k.endswith("_kB") else k] = int(parts[0])
        # normalize keys (avoid accidental duplication)
        if "MemTotal" in out:
            out["MemTotal_kB"] = out.pop("MemTotal")
    except Exception:
        pass
    return out


def host_probes() -> Dict[str, Any]:
    """Lightweight host probes for the dashboard.

    No external deps (no psutil). Keep it fast (< ~50ms typical).
    """

    disk = shutil.disk_usage(str(WORKSPACE))
    load1, load5, load15 = os.getloadavg()

    # meminfo (best-effort)
    mem: Dict[str, Any] = {}
    try:
        # manual parse (kB)
        wanted = {"MemTotal": None, "MemAvailable": None, "SwapTotal": None, "SwapFree": None}
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            for line in f:
                if ":" not in line:
                    continue
                k, rest = line.split(":", 1)
                k = k.strip()
                if k not in wanted:
                    continue
                parts = rest.strip().split()
                if parts and parts[0].isdigit():
                    wanted[k] = int(parts[0])
        mem = {
            "MemTotal_kB": wanted["MemTotal"],
            "MemAvailable_kB": wanted["MemAvailable"],
            "SwapTotal_kB": wanted["SwapTotal"],
            "SwapFree_kB": wanted["SwapFree"],
        }
    except Exception:
        mem = {"error": "meminfo_unavailable"}

    # OpenClaw gateway quick status (best-effort)
    gateway_status: Dict[str, Any]
    try:
        code, out, err = run(["openclaw", "gateway", "status"], timeout=4)
        gateway_status = {
            "ok": code == 0,
            "returncode": code,
            "stdout": out,
            "stderr": err,
        }
    except FileNotFoundError:
        gateway_status = {"ok": False, "error": "openclaw_cli_missing"}
    except Exception as e:
        gateway_status = {"ok": False, "error": f"{type(e).__name__}: {e}"}

    return {
        "host": os.uname().nodename,
        "cpu_count": os.cpu_count(),
        "loadavg": {"1": load1, "5": load5, "15": load15},
        "disk": {
            "path": str(WORKSPACE),
            "total_bytes": disk.total,
            "used_bytes": disk.used,
            "free_bytes": disk.free,
            "used_pct": round((disk.used / disk.total) * 100, 2) if disk.total else None,
        },
        "mem": mem,
        "openclaw": {"gateway_status": gateway_status},
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pretty", action="store_true")
    args = ap.parse_args()

    tasks_doc = load_tasks()

    # Minimal derived summary for UI.
    tasks = tasks_doc.get("master", {}).get("tasks", [])

    # Best-effort: enrich tasks with stable metadata from dashboard index,
    # then fill remaining gaps from TASK_LOG.
    try:
        enrich_tasks_with_task_meta(tasks)
    except Exception:
        pass
    try:
        enrich_tasks_with_log_meta(tasks, now_ms=int(time.time() * 1000))
    except Exception:
        pass
    counts = {"pending": 0, "in-progress": 0, "blocked": 0, "done": 0, "other": 0}
    for t in tasks:
        s = t.get("status")
        if s in counts:
            counts[s] += 1
        else:
            counts["other"] += 1

    doc: Dict[str, Any] = {
        "schema": "openclaw.task_state.v1",
        "generated_at": utc_now_iso(),
        "workspace": str(WORKSPACE),
        "tasks": {
            "source": str(TASKS_JSON),
            "counts": counts,
            "items": tasks,
        },
        "recent_logs": {
            "task_log": str(TASK_LOG),
            "task_log_mtime": file_mtime_iso(TASK_LOG),
        },
        "activity": activity_feed(),
        "services": {
            "systemd_user": [systemd_user_service_status(svc) for svc in SYSTEMD_USER_SERVICES],
        },
        "incidents": incidents_summary(),
        "whatsapp": {
            "inbox_path": str(WA_INBOX),
            "inbox_mtime": file_mtime_iso(WA_INBOX),
            "db_path": str(WA_DB),
            "db_mtime": file_mtime_iso(WA_DB),
            "ingest_state": read_json(WA_INGEST_STATE),
            "db_counts": wa_db_counts(WA_DB),
        },
        "notifications": {
            "cron": cron_jobs(),
        },
        "host_probes": host_probes(),
        "env": {
            # Only expose safe metadata; do NOT include secrets.
            "host": os.uname().nodename,
        },
    }

    try:
        if args.pretty:
            json.dump(doc, sys.stdout, indent=2, sort_keys=False)
            sys.stdout.write("\n")
        else:
            json.dump(doc, sys.stdout, separators=(",", ":"), sort_keys=False)
            sys.stdout.write("\n")
    except BrokenPipeError:
        # Common when piped to `head`.
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
