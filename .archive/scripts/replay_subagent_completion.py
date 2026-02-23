#!/usr/bin/env python3
"""Deterministic replay fixture for worker_kick subagent completion guard.

Creates isolated fixture files and validates:
- duplicate completion signature detection
- ack freshness behavior
- stale runningAtMs self-heal clear

Writes result JSON to data/worker_kick/replay_test_result.json by default.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import worker_kick as wk

ROOT = Path("/home/ubuntu/.openclaw/workspace")
DEFAULT_FIXTURE = ROOT / "data/worker_kick/fixtures/subagent_replay_fixture.jsonl"
DEFAULT_OUT = ROOT / "data/worker_kick/replay_test_result.json"


def _write_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def run(fixture: Path, out: Path) -> int:
    sandbox = ROOT / "data/worker_kick/replay_sandbox"
    sessions = sandbox / "sessions"
    sessions.mkdir(parents=True, exist_ok=True)
    session_file = sessions / "fixture.jsonl"
    session_file.write_text(fixture.read_text(encoding="utf-8"), encoding="utf-8")

    ack_file = sandbox / "subagent_completion_ack.json"
    jobs_file = sandbox / "jobs.json"

    now_ms = int(time.time() * 1000)
    jobs = {
        "jobs": [
            {
                "id": wk.WORKER_JOB_ID,
                "payload": {"timeoutSeconds": 120},
                "state": {"runningAtMs": now_ms - 500_000, "lastRunAtMs": now_ms - 500_000, "lastStatus": "ok"},
            }
        ]
    }
    _write_json(jobs_file, jobs)

    # Repoint module globals to sandbox paths for deterministic test.
    wk.ORCH_SESSIONS = sessions
    wk.SUBAGENT_ACK = ack_file
    wk.JOBS = jobs_file

    sig, count = wk._latest_subagent_replay_signature()
    detected = bool(sig and count >= wk.REPLAY_DUP_THRESHOLD)

    ack_fresh_before = wk._ack_fresh(sig) if sig else False
    if sig:
        wk._ack_mark(sig, count)
    ack_fresh_after = wk._ack_fresh(sig) if sig else False

    cleared = wk._clear_worker_running(jobs["jobs"][0])
    jobs_after = json.loads(jobs_file.read_text(encoding="utf-8"))
    running_after = jobs_after["jobs"][0].get("state", {}).get("runningAtMs")

    result = {
        "ok": bool(detected and (not ack_fresh_before) and ack_fresh_after and cleared and running_after is None),
        "detectedSignature": sig,
        "duplicateCount": count,
        "ackFreshBefore": ack_fresh_before,
        "ackFreshAfter": ack_fresh_after,
        "runningAtMsCleared": running_after is None,
        "clearedCallResult": cleared,
        "paths": {
            "fixture": str(fixture),
            "sandbox": str(sandbox),
            "ack": str(ack_file),
            "jobs": str(jobs_file),
            "session": str(session_file),
        },
    }

    _write_json(out, result)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["ok"] else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="Replay subagent completion fixture against worker_kick guard")
    ap.add_argument("--fixture", default=str(DEFAULT_FIXTURE), help="fixture .jsonl path")
    ap.add_argument("--out", default=str(DEFAULT_OUT), help="result json path")
    args = ap.parse_args()

    fixture = Path(args.fixture)
    out = Path(args.out)
    if not fixture.exists():
        print(f"missing fixture: {fixture}")
        return 2
    return run(fixture, out)


if __name__ == "__main__":
    raise SystemExit(main())
