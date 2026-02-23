#!/usr/bin/env python3
"""Dashboard watchdog auto-remediation with cooldown.

Checks dashboard endpoints and performs a controlled restart of task-dashboard.service
when sustained failures/latency breaches are detected.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path

ROOT = Path("/home/ubuntu/.openclaw/workspace")
STATE_PATH = ROOT / "data/task-dashboard/watchdog_state.json"
TASK_LOG_APPEND = ROOT / "scripts/task_log_append.py"


@dataclass
class ProbeResult:
    ok: bool
    reason: str
    latency_ms: float
    status: int


def _now_ms() -> int:
    return int(time.time() * 1000)


def _load_state() -> dict:
    if not STATE_PATH.exists():
        return {"history": [], "lastRestartAtMs": 0, "lastReason": None}
    try:
        return json.loads(STATE_PATH.read_text())
    except Exception:
        return {"history": [], "lastRestartAtMs": 0, "lastReason": "state_corrupt"}


def _save_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")


def _probe(url: str, timeout_sec: float, max_latency_ms: int) -> ProbeResult:
    start = time.time()
    try:
        with urllib.request.urlopen(url, timeout=timeout_sec) as resp:
            status = getattr(resp, "status", 0) or 0
            _ = resp.read(256)
        latency_ms = (time.time() - start) * 1000.0
        if status >= 400:
            return ProbeResult(False, f"http_{status}", latency_ms, status)
        if latency_ms > max_latency_ms:
            return ProbeResult(False, "latency_exceeded", latency_ms, status)
        return ProbeResult(True, "ok", latency_ms, status)
    except Exception as exc:
        latency_ms = (time.time() - start) * 1000.0
        return ProbeResult(False, f"exception:{type(exc).__name__}", latency_ms, 0)


def _append_task_log(evidence: str, status: str, blocker: str = "none", next_step: str = "Continue watchdog cadence") -> None:
    cmd = [
        "python3",
        str(TASK_LOG_APPEND),
        "--task-id",
        "310",
        "--action",
        "watchdog",
        "--status",
        status,
        "--evidence",
        evidence,
        "--blocker",
        blocker,
        "--next",
        next_step,
    ]
    subprocess.run(cmd, check=False)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://127.0.0.1:3001")
    ap.add_argument("--endpoint", action="append", default=["/api/healthz", "/api/state.json"])
    ap.add_argument("--timeout-sec", type=float, default=2.0)
    ap.add_argument("--max-latency-ms", type=int, default=800)
    ap.add_argument("--window", type=int, default=5, help="sample window length")
    ap.add_argument("--threshold", type=int, default=3, help="minimum failures in window to trigger")
    ap.add_argument("--cooldown-minutes", type=int, default=20)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force-fail", action="store_true", help="test hook: treat run as failed")
    args = ap.parse_args()

    state = _load_state()
    history = list(state.get("history", []))
    now = _now_ms()

    failed = False
    reasons = []
    worst_latency = 0.0

    if args.force_fail:
        failed = True
        reasons.append("forced_failure")
    else:
        for endpoint in args.endpoint:
            url = f"{args.base_url.rstrip('/')}/{endpoint.lstrip('/')}"
            r = _probe(url, args.timeout_sec, args.max_latency_ms)
            worst_latency = max(worst_latency, r.latency_ms)
            if not r.ok:
                failed = True
                reasons.append(f"{endpoint}:{r.reason}")

    history.append({"ts": now, "failed": failed, "reasons": reasons, "latencyMs": round(worst_latency, 1)})
    history = history[-max(args.window, 1):]
    state["history"] = history

    fail_count = sum(1 for h in history if h.get("failed"))
    cooldown_ms = max(1, args.cooldown_minutes) * 60 * 1000
    in_cooldown = (now - int(state.get("lastRestartAtMs", 0) or 0)) < cooldown_ms

    triggered = fail_count >= args.threshold and not in_cooldown

    if triggered:
        reason = ",".join(reasons) if reasons else "sustained_probe_failures"
        if args.dry_run:
            state["lastReason"] = f"dry_run:{reason}"
            _save_state(state)
            _append_task_log(
                f"Dashboard watchdog dry-run trigger: fail_count={fail_count}/{len(history)} reason={reason} latency_ms={round(worst_latency,1)}",
                "in-progress",
                next_step="Enable non-dry-run to apply controlled restart",
            )
            print("TRIGGER_DRY_RUN")
            return 0

        cmd = ["systemctl", "--user", "restart", "task-dashboard.service"]
        run = subprocess.run(cmd, capture_output=True, text=True)
        if run.returncode == 0:
            state["lastRestartAtMs"] = now
            state["lastReason"] = reason
            _save_state(state)
            _append_task_log(
                f"Dashboard watchdog restarted task-dashboard.service after fail_count={fail_count}/{len(history)} reason={reason} latency_ms={round(worst_latency,1)} cooldown_min={args.cooldown_minutes}",
                "in-progress",
                next_step="Monitor next watchdog cycles for recovery and cooldown skip behavior",
            )
            print("RESTARTED")
            return 0

        _save_state(state)
        _append_task_log(
            f"Dashboard watchdog trigger failed to restart service: rc={run.returncode} stderr={run.stderr.strip()[:200]}",
            "blocked",
            blocker="watchdog_restart_failed",
            next_step="Check systemd user manager permissions and task-dashboard.service status",
        )
        print("RESTART_FAILED")
        return 1

    _save_state(state)
    if fail_count >= args.threshold and in_cooldown:
        print("COOLDOWN_SKIP")
    else:
        print("NO_REPLY")
    return 0


if __name__ == "__main__":
    sys.exit(main())
