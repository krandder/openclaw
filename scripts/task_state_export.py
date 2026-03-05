#!/usr/bin/env python3
"""Export Taskmaster + recent TASK_LOG context into a small JSON blob for the web dashboard."""

from __future__ import annotations

import glob as globmod
import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from announce_retry_policy import decide_announce_retry
except Exception:  # optional helper; keep exporter resilient
    decide_announce_retry = None  # type: ignore[assignment]

ROOT = Path("/home/ubuntu/.openclaw/workspace")
TASKMASTER = ROOT / ".taskmaster/tasks/tasks.json"
TASK_LOG = ROOT / "TASK_LOG.md"
HOST_HEALTH = ROOT / "data/host-health/probes.json"
CRON_JOBS = Path("/home/ubuntu/.openclaw/cron/jobs.json")
CRON_HEALTH_JSON = ROOT / "data/cron-health.json"
CONCURRENCY_STATE = ROOT / "data/host-health/concurrency_state.json"
MODEL_MISMATCH_SUMMARY = ROOT / "data/models/mismatch_summary.json"
MODEL_MISMATCH_EVENTS = ROOT / "data/models/mismatch_events.jsonl"
FIVEWHY = ROOT / "5WHY.md"
EVENTS = ROOT / "data/task-dashboard/events.jsonl"
AGENT_MAP = ROOT / "data/task-dashboard/agent_map.json"
OUT = ROOT / "data/task-dashboard/state.json"
OUT_LASTGOOD = ROOT / "data/task-dashboard/state.lastgood.json"
FAOSALE_SNAPSHOT = ROOT / "data/task-dashboard/faosale_snapshot.json"
ADAPTIVE_CONCURRENCY_STATE = ROOT / "data/host-health/adaptive_concurrency_state.json"

OPENCLAW = "/usr/local/bin/openclaw"
DASHBOARD_SLO_PROBE = ROOT / "scripts/dashboard_slo_probe.py"
WORKER_CADENCE_DIAG = ROOT / "scripts/worker_cadence_diagnostics.py"
TASK_PICKER = ROOT / "scripts/task_picker.py"
LANE_PHASE2 = ROOT / "scripts/lane_runtime_phase2.py"
LANE_PHASE3 = ROOT / "scripts/lane_runtime_phase3.py"
LANE_PHASE4_AUDIT = ROOT / "scripts/lane_phase4_audit.py"


def run_dashboard_slo_probe(timeout_sec: int = 8) -> None:
    """Best-effort refresh of dashboard SLO snapshot before export."""
    try:
        if not DASHBOARD_SLO_PROBE.exists():
            return
        subprocess.run(
            ["python3", str(DASHBOARD_SLO_PROBE)],
            cwd=str(ROOT),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=timeout_sec,
            check=False,
        )
    except Exception:
        return


def read_worker_cadence_diag(timeout_sec: int = 6) -> dict[str, Any]:
    """Best-effort diagnostics for task worker cadence/overlap health."""
    try:
        if not WORKER_CADENCE_DIAG.exists():
            return {"ok": False, "reason": "missing_script"}
        p = subprocess.run(
            ["python3", str(WORKER_CADENCE_DIAG)],
            cwd=str(ROOT),
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout_sec,
            check=False,
        )
        if p.returncode != 0:
            return {"ok": False, "reason": "script_error", "stderr": (p.stderr or "")[:240]}
        raw = (p.stdout or "").strip()
        data = json.loads(raw) if raw else {}
        if isinstance(data, dict):
            data.setdefault("ok", True)
            return data
        return {"ok": False, "reason": "invalid_payload"}
    except Exception as e:
        return {"ok": False, "reason": "exception", "error": str(e)[:200]}


def read_phase2_readiness(timeout_sec: int = 6) -> dict[str, Any]:
    """Best-effort Phase 2 readiness report."""
    try:
        if not LANE_PHASE2.exists():
            return {"ok": False, "reason": "missing_script"}
        p = subprocess.run(
            ["python3", str(LANE_PHASE2), "readiness-report"],
            cwd=str(ROOT),
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout_sec,
            check=False,
        )
        if p.returncode != 0:
            return {"ok": False, "reason": "script_error", "stderr": (p.stderr or "")[:240]}
        raw = (p.stdout or "").strip()
        data = json.loads(raw) if raw else {}
        if isinstance(data, dict):
            data.setdefault("ok", True)
            return data
        return {"ok": False, "reason": "invalid_payload"}
    except Exception as e:
        return {"ok": False, "reason": "exception", "error": str(e)[:200]}


def read_phase3_readiness(timeout_sec: int = 6) -> dict[str, Any]:
    """Best-effort Phase 3 readiness report."""
    try:
        if not LANE_PHASE3.exists():
            return {"ok": False, "reason": "missing_script"}
        p = subprocess.run(
            ["python3", str(LANE_PHASE3), "readiness-report"],
            cwd=str(ROOT),
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout_sec,
            check=False,
        )
        if p.returncode != 0:
            return {"ok": False, "reason": "script_error", "stderr": (p.stderr or "")[:240]}
        raw = (p.stdout or "").strip()
        data = json.loads(raw) if raw else {}
        if isinstance(data, dict):
            data.setdefault("ok", True)
            return data
        return {"ok": False, "reason": "invalid_payload"}
    except Exception as e:
        return {"ok": False, "reason": "exception", "error": str(e)[:200]}


def read_phase4_audit(timeout_sec: int = 6) -> dict[str, Any]:
    """Best-effort Phase 4 claim/status consistency audit."""
    try:
        if not LANE_PHASE4_AUDIT.exists():
            return {"ok": False, "reason": "missing_script"}
        p = subprocess.run(
            ["python3", str(LANE_PHASE4_AUDIT)],
            cwd=str(ROOT),
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout_sec,
            check=False,
        )
        if p.returncode != 0:
            return {"ok": False, "reason": "script_error", "stderr": (p.stderr or "")[:240]}
        raw = (p.stdout or "").strip()
        data = json.loads(raw) if raw else {}
        return data if isinstance(data, dict) else {"ok": False, "reason": "invalid_payload"}
    except Exception as e:
        return {"ok": False, "reason": "exception", "error": str(e)[:200]}


def read_shadow_reconciliation(shadow_lanes: dict[str, Any], timeout_sec: int = 6) -> dict[str, Any]:
    """Compare legacy task picker selection with shadow lane recommendation."""
    legacy_pick = None
    legacy_err = None
    try:
        if TASK_PICKER.exists():
            p = subprocess.run(
                ["python3", str(TASK_PICKER), "--json"],
                cwd=str(ROOT),
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=timeout_sec,
                check=False,
            )
            if p.returncode == 0:
                raw = (p.stdout or "").strip()
                if raw and raw != "NO_TASK":
                    j = json.loads(raw)
                    if isinstance(j, dict):
                        legacy_pick = int(j.get("id")) if isinstance(j.get("id"), int) else None
            else:
                legacy_err = (p.stderr or "")[:240]
    except Exception as e:
        legacy_err = str(e)[:200]

    shadow_pick = None
    try:
        active = shadow_lanes.get("active") if isinstance(shadow_lanes, dict) else []
        runnable = shadow_lanes.get("runnable") if isinstance(shadow_lanes, dict) else []
        if isinstance(active, list) and active:
            v = active[0].get("taskId")
            shadow_pick = int(v) if isinstance(v, int) else None
        elif isinstance(runnable, list) and runnable:
            v = runnable[0].get("taskId")
            shadow_pick = int(v) if isinstance(v, int) else None
    except Exception:
        shadow_pick = None

    aligned = (legacy_pick == shadow_pick) if (legacy_pick is not None and shadow_pick is not None) else None
    return {
        "legacyPickerTaskId": legacy_pick,
        "shadowDispatcherTaskId": shadow_pick,
        "aligned": aligned,
        "legacyError": legacy_err,
        "ts": utcnow_iso(),
    }


def read_openclaw_config_path(path: str) -> str:
    try:
        p = subprocess.run(
            [OPENCLAW, "config", "get", path],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=6,
        )
        return (p.stdout or "").strip()
    except Exception:
        return ""


def _cron_runs_path(cron_id: str) -> Path:
    return Path("/home/ubuntu/.openclaw/cron/runs") / f"{cron_id}.jsonl"


def _read_cron_runs_summary(cron_id: str, max_lines: int = 200, keep: int = 25) -> dict[str, Any]:
    """Best-effort summary of a cron's recent runs.

    Reads the tail of ~/.openclaw/cron/runs/<cron_id>.jsonl, extracts the most recent
    `keep` runs, and computes simple duration stats.

    This is meant for dashboard observability only (fast, no heavy scans).
    """

    path = _cron_runs_path(cron_id)
    if not path.exists():
        return {"id": cron_id, "runs": []}

    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()[-max_lines:]
    except Exception:
        return {"id": cron_id, "runs": []}

    runs: list[dict[str, Any]] = []
    for ln in reversed(lines):
        s = (ln or "").strip()
        if not s:
            continue
        try:
            obj = json.loads(s)
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue
        # Normalize common fields.
        dur = obj.get("durationMs")
        try:
            dur = int(dur) if dur is not None else None
        except Exception:
            dur = None
        runs.append(
            {
                "ts": obj.get("ts") or obj.get("finishedAt") or obj.get("endedAt") or "",
                "status": obj.get("status") or "",
                "durationMs": dur,
                "error": (obj.get("error") or "")[:240],
            }
        )
        if len(runs) >= keep:
            break

    durs = sorted([r["durationMs"] for r in runs if isinstance(r.get("durationMs"), int)])
    p50 = None
    p95 = None
    if durs:
        p50 = durs[int(0.50 * (len(durs) - 1))]
        p95 = durs[int(0.95 * (len(durs) - 1))]

    return {
        "id": cron_id,
        "runs": list(reversed(runs)),
        "stats": {"count": len(durs), "p50Ms": p50, "p95Ms": p95},
        "last": (runs[0] if runs else None),
    }


def read_concurrency_snapshot(cron_health: dict[str, Any] | None, sessions: dict[str, Any] | None) -> dict[str, Any]:
    """Compute a lightweight concurrency/utilization snapshot.

    Includes:
    - configured max concurrency
    - active cron runs (based on jobs.json state.runningAtMs)
    - recent subagent session writes (based on session JSONL mtime)
    - saturation alert if active >= max for >10m

    This is dashboard-only; no chat output.
    """

    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)

    # Settings
    max_conc = None
    sub_max_conc = None
    try:
        max_conc = int(read_openclaw_config_path("agents.defaults.maxConcurrent") or "")
    except Exception:
        max_conc = None
    try:
        sub_max_conc = int(read_openclaw_config_path("agents.defaults.subagents.maxConcurrent") or "")
    except Exception:
        sub_max_conc = None

    # Active cron runs
    active_crons: list[dict[str, Any]] = []
    if isinstance(cron_health, dict):
        for key, j in cron_health.items():
            if not isinstance(j, dict):
                continue
            st = j.get("state") if isinstance(j.get("state"), dict) else {}
            running_at = st.get("runningAtMs")
            if running_at is None:
                continue
            try:
                running_at = int(running_at)
            except Exception:
                continue

            payload = j.get("payload") if isinstance(j.get("payload"), dict) else {}
            timeout_s = payload.get("timeoutSeconds")
            try:
                timeout_s = int(timeout_s) if timeout_s is not None else None
            except Exception:
                timeout_s = None

            dur_ms = now_ms - running_at
            # Consider it active if within timeout window (+10s grace) or timeout unknown (<10m).
            is_active = False
            if timeout_s is not None:
                is_active = dur_ms < (timeout_s * 1000 + 10_000)
            else:
                is_active = dur_ms < 10 * 60 * 1000
            if not is_active:
                continue

            active_crons.append(
                {
                    "key": key,
                    "id": j.get("id"),
                    "name": j.get("name"),
                    "runningForSec": int(dur_ms / 1000),
                    "timeoutSeconds": timeout_s,
                }
            )

    # Recent subagent session writes
    recent_subagent_writes: list[dict[str, Any]] = []
    agents = (sessions or {}).get("agents") if isinstance(sessions, dict) else {}
    if isinstance(agents, dict):
        for agent, info in agents.items():
            items = (info or {}).get("items") if isinstance(info, dict) else None
            if not isinstance(items, list):
                continue
            for it in items:
                if not isinstance(it, dict):
                    continue
                label = str(it.get("label") or "")
                if "subagent" not in label:
                    continue
                age = it.get("fileAgeSec")
                try:
                    age = int(age) if age is not None else None
                except Exception:
                    age = None
                if age is None or age > 10 * 60:
                    continue
                recent_subagent_writes.append(
                    {
                        "agent": agent,
                        "label": label,
                        "ageSec": age,
                        "model": it.get("model"),
                    }
                )

    active_count = len(active_crons)
    max_eff = max_conc if isinstance(max_conc, int) and max_conc > 0 else None

    # Saturation tracking (>10m)
    saturated = bool(max_eff is not None and active_count >= max_eff)
    state = read_json(CONCURRENCY_STATE)
    if not isinstance(state, dict):
        state = {}
    saturated_since = state.get("saturatedSinceMs")

    if saturated:
        if saturated_since is None:
            saturated_since = now_ms
    else:
        saturated_since = None

    state["saturatedSinceMs"] = saturated_since
    state["updatedAtMs"] = now_ms
    try:
        CONCURRENCY_STATE.parent.mkdir(parents=True, exist_ok=True)
        CONCURRENCY_STATE.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    except Exception:
        pass

    alert = None
    if saturated and saturated_since is not None and (now_ms - int(saturated_since)) >= 10 * 60 * 1000:
        alert = {
            "level": "SATURATED",
            "sinceMs": int(saturated_since),
            "activeCrons": active_count,
            "maxConcurrent": max_eff,
        }

    recent_key_runs = {
        "worker": _read_cron_runs_summary(KEY_CRONS["worker"]),
        "ping": _read_cron_runs_summary(KEY_CRONS["ping"]),
        "safety": _read_cron_runs_summary(KEY_CRONS["safety"]),
    }

    return {
        "settings": {
            "maxConcurrent": max_conc,
            "subagentsMaxConcurrent": sub_max_conc,
        },
        "activeCrons": sorted(active_crons, key=lambda x: (x.get("key") or "")),
        "recentSubagentWrites": sorted(recent_subagent_writes, key=lambda x: x.get("ageSec") or 999999),
        "recentKeyRuns": recent_key_runs,
        "alert": alert,
    }

KEY_CRONS = {
    "worker": "a79546d4-b303-4bf5-938b-b972a6b2ebeb",
    "ping": "ef5d92b1-031c-40de-b95e-697915c92c9e",
    "safety": "f882cf04-9d94-468f-87b2-561cf8aaa834",
    "idleWatchdog": "90ecc733-774a-4030-ae73-74d84d2e48c3",
}

def _build_session_stores() -> dict[str, Path]:
    """Build SESSION_STORES dynamically from agents/registry.json."""
    registry_path = ROOT / "agents" / "registry.json"
    stores: dict[str, Path] = {}
    try:
        if registry_path.is_file():
            reg = json.loads(registry_path.read_text(encoding="utf-8"))
            for agent in reg.get("agents", []):
                store = agent.get("sessionStore")
                if store:
                    stores[agent["id"]] = Path(store)
    except Exception:
        pass
    return stores


SESSION_STORES = _build_session_stores()


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_tail(path: Path, max_lines: int = 200) -> str:
    if not path.exists():
        return ""
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    tail = lines[-max_lines:]
    return "\n".join(tail)


def read_json(path: Path) -> Any:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def read_jsonl_tail(path: Path, max_lines: int = 250) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    tail = lines[-max_lines:]
    out: list[dict[str, Any]] = []
    for ln in tail:
        ln = (ln or "").strip()
        if not ln:
            continue
        try:
            obj = json.loads(ln)
            if isinstance(obj, dict):
                out.append(obj)
        except Exception:
            continue
    return out


def _ms_to_iso(ms: int | None) -> str | None:
    if ms is None:
        return None
    try:
        return datetime.fromtimestamp(int(ms) / 1000, tz=timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    except Exception:
        return None


def _infer_actor_type(*, source: str | None = None, by: str | None = None, session_key: str | None = None, kind: str | None = None) -> str:
    src = (source or "").strip().lower()
    who = (by or "").strip().lower()
    sk = (session_key or "").strip().lower()
    k = (kind or "").strip().lower()

    if src in {"dashboard", "telegram", "whatsapp", "signal", "imessage", "discord", "slack", "irc"}:
        return "human"
    if src.startswith("task_log"):
        return "cron"
    if "dashboard" in who or who.startswith("kas"):
        return "human"
    if ":cron:" in sk or k == "cron":
        return "cron"
    if ":telegram:" in sk or ":whatsapp:" in sk or ":signal:" in sk or ":imessage:" in sk:
        return "human"
    return "agent"


def _parse_task_log_line(ln: str) -> dict[str, Any] | None:
    """Parse a TASK_LOG.md line into a structured event (best-effort)."""

    s = (ln or "").strip()
    if not s:
        return None
    # Format: 2026-...Z | T123 | action | evidence | status=... | blocker=... | next=...
    parts = [p.strip() for p in s.split("|")]
    if len(parts) < 3:
        return None
    ts = parts[0]
    task = parts[1] if len(parts) >= 2 else ""
    action = parts[2] if len(parts) >= 3 else ""
    evidence = parts[3] if len(parts) >= 4 else ""
    tail = " | ".join(parts[4:]) if len(parts) > 4 else ""

    # Extract status/blocker/next from tail.
    status = None
    blocker = None
    nxt = None
    for seg in tail.split("|"):
        seg = seg.strip()
        if seg.startswith("status="):
            status = seg.split("=", 1)[1].strip()
        elif seg.startswith("blocker="):
            blocker = seg.split("=", 1)[1].strip()
        elif seg.startswith("next="):
            nxt = seg.split("=", 1)[1].strip()

    actor_type = _infer_actor_type(source="dashboard" if "source: dashboard" in evidence.lower() else None)

    return {
        "kind": "tasklog",
        "ts": ts,
        "task": task,
        "action": action,
        "evidence": evidence,
        "status": status,
        "blocker": blocker,
        "next": nxt,
        "actorType": actor_type,
    }


def build_activity_feed(
    *,
    tasks: list[dict[str, Any]] | None,
    sessions: dict[str, Any] | None,
    cron_health: dict[str, Any] | None,
    max_items: int = 250,
) -> list[dict[str, Any]]:
    """Merge activity from multiple sources into a single time-sorted feed."""

    events: list[dict[str, Any]] = []

    # 1) Dashboard events (status/note)
    for e in read_jsonl_tail(EVENTS, max_items):
        if isinstance(e, dict):
            if not e.get("actorType"):
                e["actorType"] = _infer_actor_type(
                    source=e.get("source"),
                    by=e.get("by"),
                    kind=e.get("kind"),
                    session_key=e.get("sessionKey"),
                )
            events.append(e)

    # 2) TASK_LOG tail
    for ln in read_tail(TASK_LOG, 120).splitlines()[-120:]:
        ev = _parse_task_log_line(ln)
        if ev:
            events.append(ev)

    # 3) Cron health -> last run summaries
    if isinstance(cron_health, dict):
        for key, j in cron_health.items():
            if not isinstance(j, dict):
                continue
            st = j.get("state") if isinstance(j.get("state"), dict) else {}
            last_ms = st.get("lastRunAtMs")
            ts = _ms_to_iso(last_ms)
            if not ts:
                continue
            events.append(
                {
                    "kind": "cron",
                    "ts": ts,
                    "cron": key,
                    "status": st.get("lastStatus"),
                    "durationMs": st.get("lastDurationMs"),
                    "consecutiveErrors": st.get("consecutiveErrors"),
                    "error": st.get("lastError"),
                    "actorType": "cron",
                }
            )

    # 4) Sessions snapshot -> last event timestamps
    try:
        agents = (sessions or {}).get("agents") if isinstance(sessions, dict) else {}
        if isinstance(agents, dict):
            for agent, info in agents.items():
                items = (info or {}).get("items") if isinstance(info, dict) else None
                if not isinstance(items, list):
                    continue
                for it in items[:25]:
                    if not isinstance(it, dict):
                        continue
                    ts = it.get("lastEventTs")
                    if not ts:
                        ts = _ms_to_iso(it.get("updatedAtMs"))
                    if not ts:
                        continue
                    session_key = it.get("sessionKey")
                    events.append(
                        {
                            "kind": "session",
                            "ts": ts,
                            "agent": agent,
                            "label": it.get("label"),
                            "sessionKey": session_key,
                            "lastEventKind": it.get("lastEventKind"),
                            "ageSec": it.get("ageSec"),
                            "actorType": _infer_actor_type(session_key=session_key, kind="session"),
                        }
                    )
    except Exception:
        pass

    def ts_key(e: dict[str, Any]) -> str:
        return str(e.get("ts") or "")

    events.sort(key=ts_key)
    return events[-max_items:]


def read_sessions_snapshot(limit_per_agent: int = 25) -> dict[str, Any]:
    """Best-effort snapshot of local agent sessions.

    This is purely for dashboard visibility (who is running / recently ran).
    We keep it small and safe: no message contents, no tokens.

    Archiving:
    - We maintain an overlay file: data/sessions/archive.json
    - Any sessionKey present in archive.json['archived'] is hidden from the
      dashboard sessions panel (but not deleted).
    """

    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    agents: dict[str, Any] = {}

    archive_path = ROOT / "data/sessions/archive.json"
    archive = read_json(archive_path)
    archived = (archive.get("archived") if isinstance(archive, dict) else {})
    if not isinstance(archived, dict):
        archived = {}

    tags_path = ROOT / "data/sessions/tags.json"
    tags_obj = read_json(tags_path)
    if not isinstance(tags_obj, dict):
        tags_obj = {}

    def normalize_tags(v: Any) -> list[str]:
        if isinstance(v, str):
            s = v.strip()
            return [s] if s else []
        if isinstance(v, list):
            out: list[str] = []
            for x in v:
                if not isinstance(x, str):
                    continue
                s = x.strip()
                if s:
                    out.append(s)
            seen = set()
            uniq: list[str] = []
            for t in out:
                if t in seen:
                    continue
                seen.add(t)
                uniq.append(t)
            return uniq
        return []

    def last_jsonl_event_kind(path: str) -> tuple[str | None, str | None]:
        """Return (kind, ts) from the last JSONL line (best-effort).

        Safety: we only extract minimal metadata fields and never include message
        contents in the dashboard export.
        """

        try:
            p = Path(path)
            if not p.exists() or not p.is_file():
                return (None, None)
            with p.open("rb") as f:
                f.seek(0, os.SEEK_END)
                size = f.tell()
                back = min(size, 8192)  # small tail window
                f.seek(-back, os.SEEK_END)
                tail = f.read(back).decode("utf-8", errors="replace")
            lines = [ln for ln in tail.splitlines() if ln.strip()]
            if not lines:
                return (None, None)
            obj = json.loads(lines[-1])
            if not isinstance(obj, dict):
                return (None, None)
            kind = obj.get("kind") or obj.get("type")
            ts = obj.get("ts") or obj.get("time")
            return ((str(kind) if kind is not None else None), (str(ts) if ts is not None else None))
        except Exception:
            return (None, None)

    for agent, store in SESSION_STORES.items():
        idx = read_json(store)
        if not isinstance(idx, dict) or not idx:
            agents[agent] = {"ok": True, "count": 0, "items": []}
            continue

        items: list[dict[str, Any]] = []
        for session_key, meta in idx.items():
            if not isinstance(meta, dict):
                continue
            if session_key in archived:
                continue
            updated_at = meta.get("updatedAt")
            try:
                updated_at_ms = int(updated_at) if updated_at is not None else None
            except Exception:
                updated_at_ms = None

            tags = normalize_tags(tags_obj.get(session_key))
            rec: dict[str, Any] = {
                "sessionKey": session_key,
                "sessionId": meta.get("sessionId"),
                "label": meta.get("label"),
                "tag": (tags[0] if tags else None),
                "tags": tags,
                "updatedAtMs": updated_at_ms,
                "ageSec": int((now_ms - updated_at_ms) / 1000) if updated_at_ms else None,
                "chatType": meta.get("chatType"),
                "model": meta.get("model"),
                "modelProvider": meta.get("modelProvider"),
                "sessionFile": meta.get("sessionFile"),
                "abortedLastRun": bool(meta.get("abortedLastRun")) if meta.get("abortedLastRun") is not None else None,
            }

            sf = meta.get("sessionFile")
            if isinstance(sf, str) and sf:
                try:
                    st = os.stat(sf)
                    rec["fileSizeBytes"] = int(st.st_size)
                    rec["fileMtimeMs"] = int(st.st_mtime * 1000)
                    rec["fileAgeSec"] = int((now_ms - int(st.st_mtime * 1000)) / 1000)

                    kind, ts = last_jsonl_event_kind(sf)
                    if kind:
                        rec["lastEventKind"] = kind
                    if ts:
                        rec["lastEventTs"] = ts
                except Exception:
                    pass

            items.append(rec)

        items.sort(key=lambda x: (x.get("updatedAtMs") is None, -(x.get("updatedAtMs") or 0)))
        agents[agent] = {"ok": True, "count": len(items), "items": items[:limit_per_agent]}

    return {"ok": True, "agents": agents}


def _parse_last_json_object(s: str) -> dict[str, Any] | None:
    s = (s or "").strip()
    start = s.find("{")
    end = s.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        return json.loads(s[start : end + 1])
    except Exception:
        return None


def read_browser_relay_health() -> dict[str, Any]:
    """Deterministic browser relay auth health (no network calls).

    Checks gateway.auth.token vs device-auth operator token and reports mismatch.
    This catches the common source of `unauthorized: device token mismatch`.
    """

    cfg_path = Path('/home/ubuntu/.openclaw/openclaw.json')
    dev_path = Path('/home/ubuntu/.openclaw/identity/device-auth.json')

    out: dict[str, Any] = {
        'ok': True,
        'mismatch': False,
        'gatewayTokenPrefix': '',
        'operatorTokenPrefix': '',
        'note': '',
    }

    try:
        cfg = json.loads(cfg_path.read_text(encoding='utf-8'))
        dev = json.loads(dev_path.read_text(encoding='utf-8'))
        gw = str((((cfg.get('gateway') or {}).get('auth') or {}).get('token')) or '').strip()
        op = str(((((dev.get('tokens') or {}).get('operator') or {}).get('token')) or '')).strip()

        out['gatewayTokenPrefix'] = gw[:8]
        out['operatorTokenPrefix'] = op[:8]

        if not gw or not op:
            out['ok'] = False
            out['note'] = 'missing_gateway_or_operator_token'
            return out

        if gw != op:
            out['ok'] = False
            out['mismatch'] = True
            out['note'] = 'device_token_mismatch_risk'
            return out

        out['note'] = 'token_match'
        return out
    except Exception as e:
        out['ok'] = False
        out['note'] = f'error:{type(e).__name__}'
        return out


def read_models_status() -> dict[str, Any]:
    """Read `openclaw models status --json` with a timeout.

    This is surfaced in the dashboard to make "unknown model" / missing-provider
    issues obvious without needing Telegram.
    """

    try:
        p = subprocess.run(
            [OPENCLAW, "models", "status", "--json"],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=15,
        )
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}

    out = p.stdout or ""
    data = _parse_last_json_object(out)
    if p.returncode != 0:
        return {"error": (out.strip()[:240] or f"rc={p.returncode}")}
    if not isinstance(data, dict):
        return {"error": (out.strip()[:240] or "no_json")}
    return data


def _read_agent_archetypes() -> list[dict[str, Any]]:
    """Read agent archetype definitions from openclaw.json."""
    try:
        oc_path = Path.home() / ".openclaw" / "openclaw.json"
        if not oc_path.is_file():
            return []
        data = json.loads(oc_path.read_text(encoding="utf-8"))
        agents_list = data.get("agents", {}).get("list", [])
        defaults = data.get("agents", {}).get("defaults", {})
        result = []
        for agent in agents_list:
            model = agent.get("model", {})
            result.append({
                "id": agent.get("id"),
                "default": agent.get("default", False),
                "primary": model.get("primary"),
                "fallbacks": model.get("fallbacks", []),
                "subagents": agent.get("subagents"),
                "thinkingDefault": defaults.get("thinkingDefault", "medium"),
            })
        return result
    except Exception:
        return []


def read_cron_health() -> dict[str, Any]:
    obj = read_json(CRON_JOBS)
    jobs = obj.get("jobs") if isinstance(obj, dict) else None
    if not isinstance(jobs, list):
        jobs = []

    out: dict[str, Any] = {}

    def safe_payload(p: Any) -> dict[str, Any]:
        if not isinstance(p, dict):
            return {}
        # Avoid exporting the full message prompt (large + contains internal policy).
        return {
            "kind": p.get("kind"),
            "model": p.get("model"),
            "thinking": p.get("thinking"),
            "timeoutSeconds": p.get("timeoutSeconds"),
        }

    for job in jobs:
        jid = str(job.get("id") or "")
        key = None
        for k, want_id in KEY_CRONS.items():
            if jid == want_id:
                key = k
                break
        if not key:
            continue

        out[key] = {
            "id": jid,
            "name": job.get("name"),
            "enabled": job.get("enabled"),
            "agentId": job.get("agentId"),
            "sessionTarget": job.get("sessionTarget"),
            "schedule": job.get("schedule"),
            "payload": safe_payload(job.get("payload")),
            "state": job.get("state"),
        }

    return out


def _fmt_schedule(schedule: Any) -> str:
    if not isinstance(schedule, dict):
        return ""
    kind = (schedule.get("kind") or "").strip()
    if kind == "cron":
        expr = schedule.get("expr") or ""
        tz = schedule.get("tz") or ""
        return f"cron {expr} {tz}".strip()
    if kind == "every":
        every_ms = schedule.get("everyMs")
        try:
            every_ms = int(every_ms) if every_ms is not None else None
        except Exception:
            every_ms = None
        if every_ms is None:
            return "every"
        sec = int(every_ms / 1000)
        if sec % 3600 == 0:
            return f"every {int(sec/3600)}h"
        if sec % 60 == 0:
            return f"every {int(sec/60)}m"
        return f"every {sec}s"
    if kind == "at":
        at = schedule.get("at") or ""
        return f"at {at}".strip()
    return kind


def read_cron_jobs_full(limit: int = 250) -> list[dict[str, Any]]:
    """Export all cron jobs with computed fields for a human-readable table.

    - Avoid exporting the full payload.message/text.
    - Bound output size (default 250 jobs).
    """

    obj = read_json(CRON_JOBS)
    jobs = obj.get("jobs") if isinstance(obj, dict) else None
    if not isinstance(jobs, list):
        jobs = []

    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)

    def safe_payload(p: Any) -> dict[str, Any]:
        if not isinstance(p, dict):
            return {}
        return {
            "kind": p.get("kind"),
            "model": p.get("model"),
            "thinking": p.get("thinking"),
            "timeoutSeconds": p.get("timeoutSeconds"),
        }

    out: list[dict[str, Any]] = []
    for job in jobs[:limit]:
        jid = str(job.get("id") or "")
        schedule = job.get("schedule") if isinstance(job.get("schedule"), dict) else {}
        state = job.get("state") if isinstance(job.get("state"), dict) else {}
        payload = safe_payload(job.get("payload"))

        last_run = state.get("lastRunAtMs")
        next_run = state.get("nextRunAtMs")
        try:
            last_run = int(last_run) if last_run is not None else None
        except Exception:
            last_run = None
        try:
            next_run = int(next_run) if next_run is not None else None
        except Exception:
            next_run = None

        last_age = int((now_ms - last_run) / 1000) if last_run is not None else None
        next_in = int((next_run - now_ms) / 1000) if next_run is not None else None

        out.append(
            {
                "id": jid,
                "name": job.get("name"),
                "enabled": job.get("enabled"),
                "agentId": job.get("agentId"),
                "sessionTarget": job.get("sessionTarget"),
                "wakeMode": job.get("wakeMode"),
                "delivery": job.get("delivery"),
                "schedule": schedule,
                "cadence": _fmt_schedule(schedule),
                "payload": payload,
                "state": state,
                "lastStatus": state.get("lastStatus"),
                "lastDurationMs": state.get("lastDurationMs"),
                "consecutiveErrors": state.get("consecutiveErrors"),
                "lastRunAgeSec": last_age,
                "nextRunInSec": next_in,
            }
        )

    return out


def build_cron_telemetry(cron_jobs: list[dict[str, Any]]) -> dict[str, Any]:
    """Persist compact cron runtime telemetry for dashboard/alerts.

    Output shape:
    {
      generatedAt, summary: {jobs, enabled, erroring, maxConsecutiveErrors},
      jobs: [{id,name,lastStatus,lastDurationMs,consecutiveErrors,lastRunAgeSec,nextRunInSec,lastError}]
    }
    """

    rows: list[dict[str, Any]] = []
    enabled = 0
    erroring = 0
    max_ce = 0

    for j in cron_jobs:
        if not isinstance(j, dict):
            continue
        st = j.get("state") if isinstance(j.get("state"), dict) else {}
        ce_raw = j.get("consecutiveErrors")
        try:
            ce = int(ce_raw) if ce_raw is not None else 0
        except Exception:
            ce = 0

        en = bool(j.get("enabled"))
        if en:
            enabled += 1
        if ce > 0 or str(j.get("lastStatus") or "").lower() in {"error", "failed", "timeout"}:
            erroring += 1
        if ce > max_ce:
            max_ce = ce

        last_error = st.get("lastError") if isinstance(st.get("lastError"), str) else st.get("lastError")
        announce_retry_decision = None
        if decide_announce_retry is not None and isinstance(last_error, str) and last_error.strip():
            try:
                announce_retry_decision = decide_announce_retry(last_error, attempt=max(1, ce), max_attempts=3)
            except Exception:
                announce_retry_decision = None

        rows.append(
            {
                "id": j.get("id"),
                "name": j.get("name"),
                "enabled": en,
                "lastStatus": j.get("lastStatus"),
                "lastRunAtMs": st.get("lastRunAtMs"),
                "lastDurationMs": j.get("lastDurationMs"),
                "consecutiveErrors": ce,
                "lastRunAgeSec": j.get("lastRunAgeSec"),
                "nextRunAtMs": st.get("nextRunAtMs"),
                "nextRunInSec": j.get("nextRunInSec"),
                "lastError": last_error,
                "announceRetryDecision": announce_retry_decision,
                "updatedAtMs": st.get("updatedAtMs"),
            }
        )

    rows.sort(key=lambda r: (-(r.get("consecutiveErrors") or 0), str(r.get("name") or "")))

    out = {
        "generatedAt": utcnow_iso(),
        "summary": {
            "jobs": len(rows),
            "enabled": enabled,
            "erroring": erroring,
            "maxConsecutiveErrors": max_ce,
        },
        "jobs": rows,
    }

    by_id = {str(r.get('id') or ''): r for r in rows}

    def _focus(cron_id: str) -> dict[str, Any] | None:
        r = by_id.get(cron_id)
        if not isinstance(r, dict):
            return None
        return {
            "cronId": r.get("id"),
            "name": r.get("name"),
            "lastRunAtMs": r.get("lastRunAtMs"),
            "lastDurationMs": r.get("lastDurationMs"),
            "lastStatus": r.get("lastStatus"),
            "consecutiveErrors": r.get("consecutiveErrors"),
            "lastRunAgeSec": r.get("lastRunAgeSec"),
            "nextRunInSec": r.get("nextRunInSec"),
        }

    out["taskWorker"] = _focus(KEY_CRONS["worker"])
    out["idleWatchdog"] = _focus(KEY_CRONS["idleWatchdog"])
    out["tasksProgressPing"] = _focus(KEY_CRONS["ping"])

    try:
        CRON_HEALTH_JSON.parent.mkdir(parents=True, exist_ok=True)
        CRON_HEALTH_JSON.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except Exception:
        pass

    return out


def read_incidents() -> list[dict[str, Any]]:
    """Parse 5WHY.md incident headings into a minimal list for a timeline view."""

    if not FIVEWHY.exists():
        return []

    lines = FIVEWHY.read_text(encoding="utf-8", errors="replace").splitlines()
    incidents: list[dict[str, Any]] = []

    cur: dict[str, Any] | None = None
    for ln in lines:
        if ln.startswith("## Incident "):
            if cur:
                incidents.append(cur)
            header = ln[len("## ") :].strip()  # "Incident YYYY-...: title"
            cur = {"header": header, "state": "unknown", "lastUpdated": "", "problem": ""}
            continue
        if not cur:
            continue

        s = (ln or "").strip()
        if s.startswith("Problem statement"):
            continue
        if cur.get("problem") == "" and s.startswith("-"):
            # First bullet under "Problem statement" tends to be informative.
            cur["problem"] = s.lstrip("- ").strip()
            continue
        if s.lower().startswith("- state:") or s.lower().startswith("state:"):
            cur["state"] = s.split(":", 1)[1].strip() if ":" in s else s
            continue
        if s.lower().startswith("- last updated:") or s.lower().startswith("last updated:"):
            cur["lastUpdated"] = s.split(":", 1)[1].strip() if ":" in s else s
            continue

    if cur:
        incidents.append(cur)

    # Keep most recent incidents first (best-effort by incident id prefix).
    def key(i: dict[str, Any]) -> str:
        h = (i.get("header") or "")
        # e.g. "Incident 2026-02-15-13: ..." -> "2026-02-15-13"
        parts = h.split(":", 1)[0].split()
        return parts[1] if len(parts) >= 2 else h

    incidents.sort(key=key, reverse=True)
    return incidents


def _load_enriched_tasks() -> list[dict[str, Any]]:
    """Load tasks from taskcore HTTP API, with legacy Taskmaster fallback."""

    # Primary: taskcore HTTP API (has all tasks including those beyond legacy file)
    try:
        import urllib.request
        req = urllib.request.Request("http://127.0.0.1:18800/tasks", method="GET")
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            items = data.get("tasks")
            if isinstance(items, list) and items:
                return items
    except Exception:
        pass

    # Fallback: raw Taskmaster tasks.
    try:
        obj = json.loads(TASKMASTER.read_text(encoding="utf-8"))
        tasks = obj.get("master", {}).get("tasks")
        return tasks if isinstance(tasks, list) else []
    except Exception:
        return []


def read_model_mismatch(max_events: int = 20) -> dict[str, Any]:
    """Read passive model-mismatch monitor outputs for dashboard surfacing."""

    summary = read_json(MODEL_MISMATCH_SUMMARY)
    if not isinstance(summary, dict):
        summary = {}

    events = read_jsonl_tail(MODEL_MISMATCH_EVENTS, max_lines=max(50, max_events * 5))
    if events:
        events = events[-max_events:]

    return {
        "summary": summary,
        "recentEvents": events,
        "eventsPath": str(MODEL_MISMATCH_EVENTS),
    }


def read_llm_usage() -> dict[str, Any]:
    """Best-effort LLM usage summary for the dashboard.

    Cheap + deterministic: read last snapshot metadata + compute today's deltas.
    """

    out: dict[str, Any] = {
        "lastSnapshot": None,
        "today": None,
    }

    snaps = ROOT / "data" / "llm-usage" / "snapshots.jsonl"
    if snaps.exists():
        try:
            # Tail a few lines and take the last valid JSON.
            lines = snaps.read_text(encoding="utf-8", errors="replace").splitlines()[-10:]
            last = None
            for ln in reversed(lines):
                s = (ln or "").strip()
                if not s:
                    continue
                try:
                    last = json.loads(s)
                    break
                except Exception:
                    continue
            if isinstance(last, dict):
                out["lastSnapshot"] = {
                    "ts": last.get("ts"),
                    "tsMs": last.get("tsMs"),
                    "count": last.get("count"),
                }
        except Exception:
            pass

    # Today deltas (fast; times out if the report script gets slow).
    try:
        p = subprocess.run(
            ["python3", str(ROOT / "scripts" / "llm_usage_report.py"), "--today", "--json"],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=4,
        )
        if p.returncode == 0:
            rep = json.loads(p.stdout or "{}")
            if isinstance(rep, dict):
                out["today"] = rep
    except Exception:
        pass

    return out



def _to_int(v: Any) -> int | None:
    try:
        if v is None:
            return None
        return int(v)
    except Exception:
        return None


def _load_env_file(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    try:
        if not path.exists():
            return out
        for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip().strip('"').strip("'")
    except Exception:
        return out
    return out


def build_ops_contract_snapshot(models_status: Any, ops_alerts: Any) -> dict[str, Any]:
    """Summarize ops-contract health for dashboard visibility."""

    required_keys = [
        "TELEGRAM_BOT_TOKEN",
        "OPENCLAW_GATEWAY_TOKEN",
        "VOYAGE_API_KEY",
        "CEREBRAS_API_KEY",
    ]
    file_env = _load_env_file(Path("/etc/openclaw/env"))

    missing_env: list[str] = []
    for key in required_keys:
        if not (os.environ.get(key) or file_env.get(key)):
            missing_env.append(key)

    ms = models_status if isinstance(models_status, dict) else {}
    resolved = str(ms.get("resolvedDefault") or ms.get("defaultModel") or "").strip()
    model_map_valid = bool(resolved and "/" in resolved)

    missing_providers = ms.get("auth", {}).get("missingProvidersInUse")
    if not isinstance(missing_providers, list):
        missing_providers = []
    fallbacks = ms.get("fallbacks")
    fallback_valid = not (fallbacks and missing_providers)

    ac = read_json(ADAPTIVE_CONCURRENCY_STATE)
    pressure = {
        "profile": None,
        "reason": None,
        "signals": None,
        "updatedAtMs": None,
    }
    if isinstance(ac, dict):
        pressure["profile"] = ac.get("profile")
        pressure["reason"] = ac.get("reason")
        pressure["updatedAtMs"] = ac.get("updatedAtMs")
        pressure["signals"] = ((ac.get("inputs") or {}).get("totalSignals") if isinstance(ac.get("inputs"), dict) else None)

    oa = ops_alerts if isinstance(ops_alerts, dict) else {}

    return {
        "requiredEnv": {
            "requiredKeys": required_keys,
            "missing": missing_env,
            "ok": len(missing_env) == 0,
        },
        "modelMap": {
            "resolvedDefault": resolved,
            "valid": model_map_valid,
        },
        "fallback": {
            "valid": fallback_valid,
            "missingProvidersInUse": missing_providers,
        },
        "rateLimitPressure": {
            "trendLevel": oa.get("level"),
            "samples": oa.get("samples"),
            "announceQueueErrorRate": oa.get("announceQueueErrorRate"),
            "wsHandshakeTimeoutRate": oa.get("wsHandshakeTimeoutRate"),
            "profile": pressure.get("profile"),
            "signals": pressure.get("signals"),
            "reason": pressure.get("reason"),
            "updatedAtMs": pressure.get("updatedAtMs"),
        },
    }


def atomic_write_dashboard_state(payload: dict[str, Any]) -> None:
    """Atomically write dashboard snapshot and refresh last-good copy.

    Consumers can safely read OUT while writes happen, and fallback readers can use
    OUT_LASTGOOD when state.json is temporarily unavailable/corrupted.
    """

    OUT.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"

    tmp = OUT.with_suffix(".json.tmp")
    tmp.write_text(body, encoding="utf-8")
    tmp.replace(OUT)

    # Keep a last-good snapshot in lockstep with successful writes.
    tmp_last = OUT_LASTGOOD.with_suffix(".json.tmp")
    tmp_last.write_text(body, encoding="utf-8")
    tmp_last.replace(OUT_LASTGOOD)


def build_ops_alert_metrics(window_minutes: int = 60) -> dict[str, Any]:
    """Compute lightweight ops alert metrics from key cron run histories."""

    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    cutoff_ms = now_ms - (max(1, window_minutes) * 60 * 1000)

    events: list[dict[str, Any]] = []
    for key in ("worker", "ping", "safety"):
        runs = _read_cron_runs_summary(KEY_CRONS[key], max_lines=300, keep=120).get("runs")
        if not isinstance(runs, list):
            continue
        for row in runs:
            if not isinstance(row, dict):
                continue
            ts = row.get("ts")
            ts_ms = _to_int(ts)
            # ISO timestamps are best-effort parsed; if parsing fails, keep sample.
            if ts_ms is None and isinstance(ts, str) and ts:
                try:
                    dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                    ts_ms = int(dt.timestamp() * 1000)
                except Exception:
                    ts_ms = None
            if ts_ms is not None and ts_ms < cutoff_ms:
                continue

            err = str(row.get("error") or "").strip().lower()
            status = str(row.get("status") or "").strip().lower()
            dur_ms = _to_int(row.get("durationMs"))
            events.append({"error": err, "status": status, "durationMs": dur_ms})

    if not events:
        return {
            "level": "UNKNOWN",
            "windowMinutes": window_minutes,
            "samples": 0,
            "announceQueueErrorRate": None,
            "wsHandshakeTimeoutRate": None,
            "serviceDeactivatingDurationSec": 0,
            "hints": ["no recent cron run history"],
        }

    total = len(events)
    announce_err = 0
    ws_timeout = 0
    deact_s = 0

    for e in events:
        err = e.get("error") or ""
        status = e.get("status") or ""
        if "announce" in err and ("error" in err or "failed" in err or status != "ok"):
            announce_err += 1
        if "handshake" in err and "timeout" in err:
            ws_timeout += 1
        if "deactivating" in err:
            dur_ms = e.get("durationMs")
            if isinstance(dur_ms, int):
                deact_s = max(deact_s, int(dur_ms / 1000))

    announce_rate = announce_err / total
    ws_rate = ws_timeout / total

    level = "OK"
    hints: list[str] = []

    if announce_rate >= 0.10:
        level = "CRIT"
        hints.append("run announce_retry_normalize + inspect failing announce jobs")
    elif announce_rate >= 0.03:
        level = "WARN"
        hints.append("check announce queue failures in cron runs")

    if ws_rate >= 0.05:
        level = "CRIT"
        hints.append("check gateway ws relay/network saturation")
    elif ws_rate >= 0.02 and level == "OK":
        level = "WARN"
        hints.append("monitor ws handshake timeouts")

    if deact_s >= 300:
        level = "CRIT"
        hints.append("service deactivating >5m: restart gateway + inspect logs")
    elif deact_s >= 120 and level == "OK":
        level = "WARN"
        hints.append("service deactivating >2m: inspect scheduler pressure")

    return {
        "level": level,
        "windowMinutes": window_minutes,
        "samples": total,
        "announceQueueErrorRate": round(announce_rate, 4),
        "wsHandshakeTimeoutRate": round(ws_rate, 4),
        "serviceDeactivatingDurationSec": deact_s,
        "hints": hints,
    }


def normalize_agent_assignments(agent_map: Any) -> list[dict[str, Any]]:
    """Normalize agent-map payload into a flat assignment list.

    Supports legacy map entries (single assignment per task) and new entries with
    assignments arrays for multi-agent/multi-subtask visibility.
    """

    if not isinstance(agent_map, dict):
        return []

    raw_items: list[dict[str, Any]] = []
    for key, entry in agent_map.items():
        if not isinstance(entry, dict):
            continue
        task_id = _to_int(entry.get("taskId"))
        if task_id is None:
            task_id = _to_int(key)
        if task_id is None:
            continue

        arr = entry.get("assignments")
        candidates = arr if isinstance(arr, list) and len(arr) > 0 else [entry]
        for a in candidates:
            if not isinstance(a, dict):
                continue
            raw_items.append(
                {
                    "taskId": task_id,
                    "subTaskId": _to_int(a.get("subTaskId")),
                    "sessionKey": str(a.get("sessionKey") or entry.get("sessionKey") or ""),
                    "label": str(a.get("label") or entry.get("label") or ""),
                    "agentId": str(a.get("agentId") or entry.get("agentId") or ""),
                    "updatedAtMs": _to_int(a.get("updatedAtMs")) or _to_int(entry.get("updatedAtMs")) or 0,
                }
            )

    dedup: dict[tuple[Any, ...], dict[str, Any]] = {}
    for it in raw_items:
        k = (
            it.get("taskId"),
            it.get("subTaskId"),
            it.get("agentId"),
            it.get("sessionKey"),
            it.get("label"),
        )
        prev = dedup.get(k)
        if prev is None or int(it.get("updatedAtMs") or 0) >= int(prev.get("updatedAtMs") or 0):
            dedup[k] = it

    out = list(dedup.values())
    out.sort(
        key=lambda x: (
            int(x.get("taskId") or 0),
            int(x.get("subTaskId") or 1000000000) if x.get("subTaskId") is not None else 1000000000,
            str(x.get("agentId") or ""),
            str(x.get("label") or ""),
        )
    )
    return out

def _build_shadow_lane_state(tasks: list[dict[str, Any]]) -> dict[str, Any]:
    """Read-only shadow lane model projection (Phase 1.1).

    This does not alter task authority/state; it only groups current tasks into
    lane buckets for observability and reconciliation.
    """
    active: list[dict[str, Any]] = []
    runnable: list[dict[str, Any]] = []
    blocked: list[dict[str, Any]] = []
    backlog: list[dict[str, Any]] = []
    waiting: list[dict[str, Any]] = []

    by_id: dict[int, dict[str, Any]] = {}
    for t in tasks:
        if isinstance(t, dict) and isinstance(t.get("id"), int):
            by_id[int(t.get("id"))] = t

    def _deps(t: dict[str, Any]) -> list[int]:
        raw = t.get("dependsOn")
        if not isinstance(raw, list):
            raw = t.get("dependencies") if isinstance(t.get("dependencies"), list) else []
        out: list[int] = []
        for x in raw:
            try:
                out.append(int(x))
            except Exception:
                continue
        return out

    def _deps_done(t: dict[str, Any]) -> bool:
        for d in _deps(t):
            dt = by_id.get(int(d))
            if not isinstance(dt, dict) or dt.get("status") != "done":
                return False
        return True

    for t in tasks:
        if not isinstance(t, dict):
            continue
        tid = t.get("id")
        st = str(t.get("status") or "pending")
        item = {
            "taskId": tid,
            "title": t.get("title"),
            "priority": t.get("priority"),
            "status": st,
        }
        if st == "in-progress":
            active.append(item)
        elif st == "pending":
            if _deps_done(t):
                runnable.append(item)
            else:
                item["blockedByDeps"] = True
                blocked.append(item)
        elif st in {"blocked", "stuck"}:
            blocked.append(item)
        elif st == "backlog":
            backlog.append(item)
        elif st == "done":
            waiting.append(item)
        else:
            waiting.append(item)

    def _sort(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        pr = {"high": 0, "medium": 1, "low": 2}
        return sorted(
            items,
            key=lambda x: (
                pr.get(str(x.get("priority") or "medium").lower(), 3),
                int(x.get("taskId") or 10**9),
            ),
        )

    active = _sort(active)
    runnable = _sort(runnable)
    blocked = _sort(blocked)
    backlog = _sort(backlog)

    configured_cap = 1
    try:
        raw_cap = read_openclaw_config_path("agents.defaults.maxConcurrent")
        configured_cap = int(raw_cap) if str(raw_cap).strip() else 1
    except Exception:
        configured_cap = 1

    invariant_violations: list[dict[str, Any]] = []
    if len(active) > configured_cap:
        invariant_violations.append(
            {
                "code": "active_over_cap",
                "level": "warn",
                "message": f"Active lanes {len(active)} exceed configured cap {configured_cap}.",
                "active": len(active),
                "cap": configured_cap,
            }
        )

    active_ids = {int(x.get("taskId")) for x in active if isinstance(x.get("taskId"), int)}
    blocked_ids = {int(x.get("taskId")) for x in blocked if isinstance(x.get("taskId"), int)}
    overlap = sorted(active_ids.intersection(blocked_ids))
    if overlap:
        invariant_violations.append(
            {
                "code": "blocked_active_overlap",
                "level": "error",
                "message": "Blocked lanes must not appear in active bucket.",
                "taskIds": overlap[:30],
            }
        )

    stale_markers = []
    for x in active:
        tid = x.get("taskId")
        try:
            if isinstance(tid, int):
                stale_markers.append({"taskId": tid, "staleRule": "no_delta_gt_10m_not_implemented"})
        except Exception:
            continue

    return {
        "version": "v0-shadow-readonly",
        "generatedAt": utcnow_iso(),
        "counts": {
            "active": len(active),
            "runnable": len(runnable),
            "blocked": len(blocked),
            "backlog": len(backlog),
            "waiting": len(waiting),
        },
        "active": active[:50],
        "runnable": runnable[:100],
        "blocked": blocked[:100],
        "backlog": backlog[:100],
        "waiting": waiting[:50],
        "invariants": {
            "configuredActiveCap": configured_cap,
            "violations": invariant_violations,
            "staleMarkers": stale_markers[:50],
        },
        "policy": {
            "readOnly": True,
            "authority": "taskmaster",
            "note": "Projection only; no dispatch/state mutation.",
        },
    }


def _compute_runtime_baseline(tasks: list[dict[str, Any]], sessions: dict[str, Any] | None, cron_health: dict[str, Any] | None) -> dict[str, Any]:
    """Compute Phase-0 baseline runtime fields for dashboard visibility.

    Returns compact telemetry for:
    - active task focus
    - owner session key (best-effort from agent assignments)
    - worker runtime markers (last/next run, active)
    - last meaningful task delta from TASK_LOG
    """
    active_task = None
    inprog = [t for t in tasks if isinstance(t, dict) and (t.get("status") == "in-progress")]
    if inprog:
        inprog.sort(key=lambda x: int(x.get("id") or 10**9))
        active_task = inprog[0]

    owner_session_key = None
    if isinstance(active_task, dict):
        assigns = active_task.get("agentAssignments")
        if isinstance(assigns, list) and assigns:
            owner_session_key = assigns[0].get("sessionKey") or None

    # worker markers from cron job state
    worker = None
    if isinstance(cron_health, dict):
        for _, j in cron_health.items():
            if isinstance(j, dict) and j.get("name") == "Task worker":
                worker = j
                break

    worker_state = worker.get("state") if isinstance(worker, dict) and isinstance(worker.get("state"), dict) else {}
    last_run_at_ms = worker_state.get("lastRunAtMs")
    next_run_at_ms = worker_state.get("nextRunAtMs")

    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    worker_active = False
    running_at = worker_state.get("runningAtMs")
    if isinstance(running_at, (int, float)):
        worker_active = (now_ms - int(running_at)) < 15 * 60 * 1000

    # best-effort current worker run/session pointer from sessions snapshot
    worker_session_key = None
    if isinstance(sessions, dict):
        agents = sessions.get("agents") if isinstance(sessions.get("agents"), dict) else {}
        orch = agents.get("overseer") or agents.get("orchestrator")
        orch = orch if isinstance(orch, dict) else None
        items = orch.get("items") if isinstance(orch, dict) and isinstance(orch.get("items"), list) else []
        cands = [i for i in items if isinstance(i, dict) and str(i.get("label") or "").startswith("agent:overseer:cron:") or str(i.get("label") or "").startswith("agent:orchestrator:cron:")]
        if cands:
            cands.sort(key=lambda x: int(x.get("updatedAtMs") or 0), reverse=True)
            worker_session_key = cands[0].get("label")

    # last meaningful delta for active task from TASK_LOG
    last_delta = None
    try:
        tail = TASK_LOG.read_text(encoding="utf-8", errors="replace").splitlines()[-300:]
        tid = int(active_task.get("id")) if isinstance(active_task, dict) and active_task.get("id") is not None else None
        if tid is not None:
            needle = f"| T{tid} |"
            for ln in reversed(tail):
                if needle in ln and "| start |" not in ln:
                    parts = [p.strip() for p in ln.split("|")]
                    if len(parts) >= 4:
                        last_delta = {"timestamp": parts[0], "action": parts[2], "summary": parts[3][:220]}
                    else:
                        last_delta = {"line": ln[:260]}
                    break
    except Exception:
        pass

    stale_alert = None
    if isinstance(last_run_at_ms, (int, float)):
        age_ms = now_ms - int(last_run_at_ms)
        if age_ms > 12 * 60 * 1000:
            stale_alert = {
                "level": "warn",
                "code": "worker_cadence_missed",
                "message": "Task worker has not completed a run in over 12 minutes.",
                "lastRunAgeSec": int(age_ms / 1000),
            }

    return {
        "activeTaskId": active_task.get("id") if isinstance(active_task, dict) else None,
        "activeTaskTitle": active_task.get("title") if isinstance(active_task, dict) else None,
        "ownerSessionKey": owner_session_key,
        "taskWorker": {
            "lastRunAtMs": last_run_at_ms,
            "nextRunAtMs": next_run_at_ms,
            "isActive": worker_active,
            "sessionKey": worker_session_key,
            "staleAlert": stale_alert,
        },
        "lastMeaningfulDelta": last_delta,
    }


GATEWAY_LOG_DIR = Path("/tmp/openclaw")
MODEL_SKIP_LIST = ROOT / "data/model-skip-list.json"

_RE_CLI_EXEC = re.compile(r"cli exec: provider=(\S+) model=(\S+)")


def parse_model_health_from_gateway_log(window_minutes: int = 60) -> dict[str, Any]:
    """Parse gateway logs and aggregate per-model health metrics.

    Reads today's gateway log, correlates cli exec→stdout pairs, and computes
    success rates, latency, and health status per composite model ID.
    """
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    log_files = sorted(GATEWAY_LOG_DIR.glob(f"openclaw-{today}.log"))
    if not log_files:
        return {}

    log_path = log_files[-1]
    cutoff = datetime.now(timezone.utc).timestamp() - (window_minutes * 60)

    # Collect exec and stdout entries
    execs: list[dict[str, Any]] = []  # {provider, model, ts, line_no}
    results: list[dict[str, Any]] = []  # {subtype, duration_ms, duration_api_ms, is_error, ts, line_no}
    fallbacks: list[dict[str, Any]] = []  # {reason, ts}

    try:
        with open(log_path, "r", encoding="utf-8", errors="replace") as f:
            for line_no, raw_line in enumerate(f, 1):
                raw_line = raw_line.strip()
                if not raw_line:
                    continue

                # Quick pre-filter to avoid JSON parsing every line
                if "cli exec:" not in raw_line and "cli stdout:" not in raw_line and "Gateway agent failed" not in raw_line:
                    continue

                try:
                    entry = json.loads(raw_line)
                except (json.JSONDecodeError, ValueError):
                    continue

                ts_str = entry.get("time") or (entry.get("_meta", {}).get("date", ""))
                if not ts_str:
                    continue
                try:
                    ts = datetime.fromisoformat(ts_str.replace("+00:00", "+00:00")).timestamp()
                except (ValueError, TypeError):
                    continue
                if ts < cutoff:
                    continue

                msg = entry.get("1", "")

                if msg.startswith("cli exec:"):
                    m = _RE_CLI_EXEC.search(msg)
                    if m:
                        execs.append({
                            "provider": m.group(1),
                            "model": m.group(2),
                            "ts": ts,
                            "line_no": line_no,
                        })

                elif msg.startswith("cli stdout:"):
                    # Extract the JSON result from the stdout message
                    json_start = msg.find("{")
                    if json_start >= 0:
                        try:
                            result_data = json.loads(msg[json_start:])
                            results.append({
                                "subtype": result_data.get("subtype", "unknown"),
                                "duration_ms": result_data.get("duration_ms", 0),
                                "duration_api_ms": result_data.get("duration_api_ms", 0),
                                "is_error": result_data.get("is_error", False),
                                "ts": ts,
                                "line_no": line_no,
                            })
                        except (json.JSONDecodeError, ValueError):
                            pass

                elif "Gateway agent failed" in msg:
                    reason = "unknown"
                    if "timeout" in msg.lower() or "timed out" in msg.lower():
                        reason = "timeout"
                    elif "service restart" in msg.lower():
                        reason = "service_restart"
                    elif "Unknown agent" in msg:
                        reason = "unknown_agent"
                    else:
                        reason = "error"
                    fallbacks.append({"reason": reason, "ts": ts})

    except (OSError, IOError):
        return {}

    # Correlate exec→stdout pairs by sequential order
    # Each exec is followed by its corresponding stdout (or a fallback)
    pairs: list[dict[str, Any]] = []
    result_idx = 0
    for ex in execs:
        # Find the next result after this exec
        while result_idx < len(results) and results[result_idx]["line_no"] <= ex["line_no"]:
            result_idx += 1
        if result_idx < len(results):
            res = results[result_idx]
            pairs.append({
                "provider": ex["provider"],
                "model": ex["model"],
                "ts": ex["ts"],
                "subtype": res["subtype"],
                "duration_ms": res["duration_ms"],
                "duration_api_ms": res["duration_api_ms"],
                "is_error": res["is_error"],
                "success": res["subtype"] == "success" and not res["is_error"],
            })
            result_idx += 1
        else:
            # No result found — treat as pending/unknown (don't count)
            pass

    # Aggregate per composite model ID (provider/model)
    models: dict[str, dict[str, Any]] = {}
    for p in pairs:
        key = f"{p['provider']}/{p['model']}"
        if key not in models:
            models[key] = {
                "modelId": key,
                "totalRuns": 0,
                "successes": 0,
                "failures": 0,
                "lastSuccess": None,
                "lastFailure": None,
                "lastErrorReason": None,
                "durations": [],
                "apiDurations": [],
            }
        m = models[key]
        m["totalRuns"] += 1
        if p["success"]:
            m["successes"] += 1
            ts_iso = datetime.fromtimestamp(p["ts"], tz=timezone.utc).isoformat()
            if not m["lastSuccess"] or ts_iso > m["lastSuccess"]:
                m["lastSuccess"] = ts_iso
            m["durations"].append(p["duration_ms"])
            m["apiDurations"].append(p["duration_api_ms"])
        else:
            m["failures"] += 1
            ts_iso = datetime.fromtimestamp(p["ts"], tz=timezone.utc).isoformat()
            if not m["lastFailure"] or ts_iso > m["lastFailure"]:
                m["lastFailure"] = ts_iso
            m["lastErrorReason"] = p.get("subtype", "error")

    # Add fallback events as context
    total_fallbacks = len(fallbacks)

    # Compute final metrics
    result: dict[str, Any] = {}
    for key, m in models.items():
        total = m["totalRuns"]
        success_rate = m["successes"] / total if total > 0 else 0
        durations = sorted(m["durations"]) if m["durations"] else []
        api_durations = m["apiDurations"]

        avg_duration = int(sum(durations) / len(durations)) if durations else None
        p95_duration = int(durations[int(len(durations) * 0.95)]) if len(durations) >= 2 else (durations[0] if durations else None)
        avg_api_duration = int(sum(api_durations) / len(api_durations)) if api_durations else None

        if total == 0:
            status = "unknown"
        elif success_rate > 0.8:
            status = "healthy"
        elif success_rate >= 0.2:
            status = "degraded"
        else:
            status = "down"

        result[key] = {
            "modelId": key,
            "totalRuns": total,
            "successes": m["successes"],
            "failures": m["failures"],
            "successRate": round(success_rate, 3),
            "lastSuccess": m["lastSuccess"],
            "lastFailure": m["lastFailure"],
            "lastErrorReason": m["lastErrorReason"],
            "avgDurationMs": avg_duration,
            "p95DurationMs": p95_duration,
            "avgApiDurationMs": avg_api_duration,
            "status": status,
        }

    return {
        "models": result,
        "windowMinutes": window_minutes,
        "totalFallbacks": total_fallbacks,
        "parsedAt": utcnow_iso(),
    }


def read_model_skip_list() -> dict[str, Any]:
    """Read the model skip list state file."""
    try:
        if MODEL_SKIP_LIST.exists():
            return json.loads(MODEL_SKIP_LIST.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {"skipped": {}}


def main() -> None:
    tasks = _load_enriched_tasks()

    counts: dict[str, int] = {}
    for t in tasks:
        st = t.get("status", "pending")
        counts[st] = counts.get(st, 0) + 1

    sessions = read_sessions_snapshot()
    cron_health = read_cron_health()
    cron_jobs = read_cron_jobs_full()
    cron_telemetry = build_cron_telemetry(cron_jobs)

    # Keep SLO snapshot fresh on each state export without introducing a separate writer.
    run_dashboard_slo_probe()

    agent_map = read_json(AGENT_MAP)
    agent_assignments = normalize_agent_assignments(agent_map)

    by_task: dict[int, list[dict[str, Any]]] = {}
    for a in agent_assignments:
        tid = _to_int(a.get("taskId"))
        if tid is None:
            continue
        by_task.setdefault(tid, []).append(a)

    for t in tasks:
        tid = _to_int(t.get("id")) if isinstance(t, dict) else None
        if tid is None:
            continue
        items = by_task.get(tid, [])
        t["agentAssignments"] = sorted(items, key=lambda x: int(x.get("updatedAtMs") or 0), reverse=True)

    models_status = read_models_status()
    ops_alerts = build_ops_alert_metrics(window_minutes=60)
    ops_contract = build_ops_contract_snapshot(models_status=models_status, ops_alerts=ops_alerts)
    runtime_baseline = _compute_runtime_baseline(tasks=tasks, sessions=sessions, cron_health=cron_health)
    shadow_lanes = _build_shadow_lane_state(tasks=tasks)
    shadow_reconciliation = read_shadow_reconciliation(shadow_lanes=shadow_lanes)

    worker_cadence = read_worker_cadence_diag()
    phase2_readiness = read_phase2_readiness()
    phase3_readiness = read_phase3_readiness()
    phase4_audit = read_phase4_audit()

    payload: dict[str, Any] = {
        "generatedAt": utcnow_iso(),
        # Compatibility fields for dashboard canary/degraded-schema gate.
        # The server may overwrite these with live values, but exporter-level
        # defaults keep /api/state.json schema stable even before server reloads.
        "freshnessAgeSec": 0,
        "degraded": False,
        "fallbackReason": "none",
        "authRequired": bool(os.environ.get("DASH_TOKEN", "").strip()),
        "counts": counts,
        "tasks": tasks,
        "master": {"tasks": tasks},
        "taskLogTail": read_tail(TASK_LOG, 120),
        "activityTail": build_activity_feed(tasks=tasks, sessions=sessions, cron_health=cron_health, max_items=250),
        "hostHealth": read_json(HOST_HEALTH),
        "concurrency": read_concurrency_snapshot(cron_health, sessions),
        "modelsStatus": models_status,
        "agentArchetypes": _read_agent_archetypes(),
        "modelMismatch": read_model_mismatch(),
        "browserRelayHealth": read_browser_relay_health(),
        "llmUsage": read_llm_usage(),
        "cronHealth": cron_health,
        "cronJobs": cron_jobs,
        "cronTelemetry": cron_telemetry,
        "opsAlerts": ops_alerts,
        "opsContract": ops_contract,
        "runtimeBaseline": runtime_baseline,
        "workerCadence": worker_cadence,
        "shadowLanes": shadow_lanes,
        "shadowReconciliation": shadow_reconciliation,
        "phase2Readiness": phase2_readiness,
        "phase3Readiness": phase3_readiness,
        "phase4Audit": phase4_audit,
        "dashboardSlo": read_json(ROOT / "data/task-dashboard/slo.json"),
        "sessions": sessions,
        "agentMap": agent_map,
        "agentAssignments": agent_assignments,
        "incidents": read_incidents(),
        "faosaleSnapshot": read_json(FAOSALE_SNAPSHOT),
        "modelHealth": parse_model_health_from_gateway_log(),
        "modelSkipList": read_model_skip_list(),
    }

    atomic_write_dashboard_state(payload)


if __name__ == "__main__":
    main()
