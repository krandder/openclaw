#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

WORKER_JOB_ID = "a79546d4-b303-4bf5-938b-b972a6b2ebeb"
SESSIONS_GLOB = Path("/home/ubuntu/.openclaw/agents")
CRON_JOBS_PATH = Path("/home/ubuntu/.openclaw/cron/jobs.json")

# Full fanout contract (when subagents are enabled)
REQUIRED_ENABLED = {
    "taskmaster_before_spawn": "call taskmaster_spawn.py before sessions_spawn",
    "consume_split_lanes": "use splitTaskIds as child lanes",
    "mapping_via_agent_map": "persist splitTaskId->session mapping via agent_map_update",
}

# Phase-disabled contract (current expected mode)
REQUIRED_DISABLED = {
    "phase_disabled_flag": "Subagents are disabled in this phase",
    "phase_disabled_no_spawn": "do not call sessions_spawn",
    "envelope_contract": "TASK_ENVELOPE",
}


def iter_jsonl(path: Path):
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except Exception:
                continue
    except Exception:
        return


def _session_files() -> list[Path]:
    files: list[Path] = []
    if not SESSIONS_GLOB.exists():
        return files
    for p in SESSIONS_GLOB.glob("*/sessions/*.jsonl"):
        files.append(p)
    files.sort()
    return files


def latest_worker_prompt() -> tuple[Path | None, str, str]:
    latest_ts = ""
    latest_msg = ""
    latest_path: Path | None = None

    for p in _session_files():
        for row in iter_jsonl(p):
            if row.get("type") != "message":
                continue
            msg = row.get("message") or {}
            if msg.get("role") != "user":
                continue
            content = msg.get("content") or []
            if not isinstance(content, list):
                continue
            text_parts = []
            for c in content:
                if isinstance(c, dict) and c.get("type") == "text" and isinstance(c.get("text"), str):
                    text_parts.append(c["text"])
            text = "\n".join(text_parts)
            if f"[cron:{WORKER_JOB_ID} Task worker]" not in text:
                continue
            ts = str(row.get("timestamp") or "")
            if ts >= latest_ts:
                latest_ts = ts
                latest_msg = text
                latest_path = p

    return latest_path, latest_ts, latest_msg


def _load_cron_payload_text() -> str:
    try:
        data = json.loads(CRON_JOBS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return ""

    jobs = data.get("jobs") if isinstance(data, dict) else None
    if not isinstance(jobs, list):
        return ""

    for job in jobs:
        if not isinstance(job, dict):
            continue
        if str(job.get("id") or "") != WORKER_JOB_ID:
            continue
        payload = job.get("payload") if isinstance(job.get("payload"), dict) else {}
        for key in ("message", "text"):
            v = payload.get(key)
            if isinstance(v, str) and v.strip():
                return v
    return ""


def _checks(text: str, required: dict[str, str]) -> dict[str, bool]:
    return {k: (snippet in text) for k, snippet in required.items()}


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate Task worker fanout contract text in latest cron prompt")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    src, ts, text = latest_worker_prompt()
    if not text:
        out: dict[str, Any] = {
            "ok": False,
            "error": "worker_prompt_not_found",
            "jobId": WORKER_JOB_ID,
            "sourceRoot": str(SESSIONS_GLOB),
        }
        print(json.dumps(out, ensure_ascii=False))
        return 1

    phase_disabled = REQUIRED_DISABLED["phase_disabled_flag"] in text
    mode = "phase_disabled" if phase_disabled else "fanout_enabled"

    checks = _checks(text, REQUIRED_DISABLED if phase_disabled else REQUIRED_ENABLED)
    ok = all(checks.values())

    cron_payload_text = _load_cron_payload_text()
    ready_when_enabled_checks = _checks(cron_payload_text, REQUIRED_ENABLED) if cron_payload_text else {}

    out = {
        "ok": ok,
        "jobId": WORKER_JOB_ID,
        "mode": mode,
        "phaseDisabled": phase_disabled,
        "source": str(src) if src else None,
        "sourceRoot": str(SESSIONS_GLOB),
        "timestamp": ts,
        "checks": checks,
        "cronPayloadChecks": ready_when_enabled_checks,
        "readyWhenEnabled": bool(ready_when_enabled_checks) and all(ready_when_enabled_checks.values()),
    }
    print(json.dumps(out, ensure_ascii=False))
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
