"""Write operations — state changes, event logging, export, startup."""
from __future__ import annotations

import ipaddress
import json
import os
import re
import socket
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import config as C
from . import queries as Q


def save_tasks(obj: dict[str, Any]) -> None:
    tmp = C.TASKMASTER.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(C.TASKMASTER)

def save_task_meta(obj: dict[str, Any]) -> None:
    C.TASK_META.parent.mkdir(parents=True, exist_ok=True)
    tmp = C.TASK_META.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(C.TASK_META)


INCIDENTS_DB = C.ROOT / "data" / "incidents" / "incidents.db"

def save_session_tags(obj: dict[str, Any]) -> None:
    C.SESS_TAGS.parent.mkdir(parents=True, exist_ok=True)
    tmp = C.SESS_TAGS.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(C.SESS_TAGS)

def append_task_log(line: str) -> None:
    C.TASK_LOG.parent.mkdir(parents=True, exist_ok=True)
    with C.TASK_LOG.open("a", encoding="utf-8") as f:
        f.write(line.rstrip("\n") + "\n")

def append_event(evt: dict[str, Any]) -> None:
    C.EVENTS.parent.mkdir(parents=True, exist_ok=True)
    with C.EVENTS.open("a", encoding="utf-8") as f:
        f.write(json.dumps(evt, ensure_ascii=False) + "\n")

def _append_structured_transition(*, task_id: int, status: str, old_status: str, who: str, reason_code: str | None = None) -> None:
    if not C.TASK_LOG_APPEND.exists():
        return
    run_id, lane_path = Q._last_lane_run(task_id)
    now_ms = C.utcnow_ms()
    run_id = run_id or f"dashboard-{task_id}-{now_ms}"
    lane_path = lane_path or f"T{task_id}"
    evidence = f"Dashboard status change {old_status} -> {status} by {who}."
    next_step = "Proceed to next runnable task." if status == "done" else "Continue task execution."
    cmd = [
        "python3",
        str(C.TASK_LOG_APPEND),
        "--task-id",
        str(task_id),
        "--action",
        "status_transition",
        "--evidence",
        evidence,
        "--status",
        status,
        "--run-id",
        run_id,
        "--lane-path",
        lane_path,
        "--owner-session-key",
        f"dashboard:{who}",
        "--phase",
        "phase4",
        "--next",
        next_step,
    ]
    if reason_code:
        cmd += ["--reason-code", reason_code]
    subprocess.run(cmd, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, text=True)

def _append_agent_map_assignment(task_id: int, session_key: str, session_file: str, label: str = "", agent_id: str = "overseer") -> None:
    try:
        amap = json.loads(C.AGENT_MAP.read_text(encoding="utf-8")) if C.AGENT_MAP.exists() else {}
        if not isinstance(amap, dict):
            amap = {}
        now = C.utcnow_ms()
        key = str(int(task_id))
        entry = amap.get(key) if isinstance(amap.get(key), dict) else {"taskId": int(task_id)}
        assignment = {
            "taskId": int(task_id),
            "subTaskId": None,
            "sessionKey": session_key,
            "sessionFile": session_file,
            "label": label or f"T{int(task_id)} overseer-worker",
            "agentId": agent_id or "overseer",
            "updatedAtMs": now,
        }
        arr = entry.get("assignments") if isinstance(entry.get("assignments"), list) else []
        dedup = [a for a in arr if not (isinstance(a, dict) and str(a.get("sessionKey") or "") == session_key)]
        dedup.append(assignment)
        entry.update({
            "taskId": int(task_id),
            "sessionKey": session_key,
            "sessionFile": session_file,
            "label": assignment["label"],
            "agentId": assignment["agentId"],
            "subTaskId": None,
            "updatedAtMs": now,
            "assignments": dedup[-20:],
        })
        amap[key] = entry
        C.AGENT_MAP.parent.mkdir(parents=True, exist_ok=True)
        tmp = C.AGENT_MAP.with_suffix('.tmp')
        tmp.write_text(json.dumps(amap, indent=2, ensure_ascii=False) + "\n", encoding='utf-8')
        tmp.replace(C.AGENT_MAP)
    except Exception:
        return

def run_export() -> None:
    """Best-effort exporter with timeout/backpressure.

    Avoid hanging request handlers when exporter stalls.
    """
    # C._LAST_EXPORT_TS accessed via C module
    now = time.time()
    # If we have a recent snapshot, avoid re-export storm.
    if C.STATE.exists() and (now - C._LAST_EXPORT_TS) < 2.0:
        return
    if not C._EXPORT_LOCK.acquire(blocking=False):
        return
    t0 = time.monotonic()
    ok = True
    err: str | None = None
    try:
        C.EXPORTER_LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(C.EXPORTER_LOG, "a") as logf:
            p = subprocess.run(
                ["python3", str(C.EXPORTER)],
                stdout=subprocess.DEVNULL,
                stderr=logf,
                timeout=45,
                check=False,
            )
            if p.returncode != 0:
                ok = False
                err = f"export_rc_{p.returncode}"
        C._LAST_EXPORT_TS = time.time()
    except subprocess.TimeoutExpired:
        ok = False
        err = "export_timeout_45s"
    except Exception as e:
        ok = False
        err = f"{type(e).__name__}: {e}"[:240]
    finally:
        duration_ms = int((time.monotonic() - t0) * 1000)
        _write_exporter_heartbeat(ok=ok, duration_ms=duration_ms, error=err)
        C._EXPORT_LOCK.release()

def run_sync() -> None:
    os.system(f"python3 {C.SYNC} >/dev/null 2>&1")

def backup_file(path: Path) -> Path:
    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    bak = path.with_suffix(path.suffix + f".bak.{ts}")
    bak.write_bytes(path.read_bytes())
    return bak

def _write_exporter_heartbeat(*, ok: bool, duration_ms: int, error: str | None = None) -> None:
    """Write heartbeat on every export attempt (success or failure)."""
    try:
        C.HEARTBEAT.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
            "ok": ok,
            "durationMs": duration_ms,
            "error": error or "",
        }
        tmp = C.HEARTBEAT.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(C.HEARTBEAT)
    except Exception:
        pass

def _periodic_export_loop():
    """Background thread: re-export state.json every 30s."""
    _STALENESS_WARN_SEC = 300  # 5 minutes
    while True:
        time.sleep(30)
        try:
            run_export()
        except Exception:
            pass
        # Staleness alert: warn if state.json hasn't been updated in 5 minutes.
        try:
            if C.STATE.exists():
                age_sec = time.time() - C.STATE.stat().st_mtime
                if age_sec > _STALENESS_WARN_SEC:
                    print(f"[WARN] state.json is {age_sec:.0f}s stale (threshold {_STALENESS_WARN_SEC}s)", flush=True)
        except Exception:
            pass

def validate_startup_or_exit(host: str, port: int) -> None:
    checks: list[dict[str, Any]] = []
    remediation: list[str] = []
    ok = True

    # Bind address must be a valid IPv4 address (not wildcard).
    try:
        ip = ipaddress.ip_address(host)
        good = isinstance(ip, ipaddress.IPv4Address) and not ip.is_unspecified
        checks.append({"name": "bind_ipv4", "ok": good, "detail": host})
        if not good:
            ok = False
            remediation.append("Set DASH_BIND to a concrete IPv4 (not 0.0.0.0).")
    except Exception:
        ok = False
        checks.append({"name": "bind_ipv4", "ok": False, "detail": host})
        remediation.append("Set DASH_BIND to a valid IPv4 address.")

    # Port must be usable and in range.
    port_ok = isinstance(port, int) and 1 <= port <= 65535
    checks.append({"name": "port_range", "ok": port_ok, "detail": port})
    if not port_ok:
        ok = False
        remediation.append("Set DASH_PORT to an integer between 1 and 65535.")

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
            "healthFile": str(C.STARTUP_HEALTH),
        }
        print(json.dumps(msg, ensure_ascii=False), flush=True)
        raise SystemExit(2)

def _write_startup_health(ok: bool, host: str, port: int, checks: list[dict[str, Any]], remediation: list[str]) -> None:
    payload = {
        "ts": C.utcnow_iso(),
        "ok": bool(ok),
        "bind": host,
        "port": int(port),
        "checks": checks,
        "remediation": remediation,
    }
    C.STARTUP_HEALTH.parent.mkdir(parents=True, exist_ok=True)
    tmp = C.STARTUP_HEALTH.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(C.STARTUP_HEALTH)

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

