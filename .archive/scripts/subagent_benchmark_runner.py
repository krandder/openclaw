#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_WORKLOAD = ROOT / "data/subagent-bench/fixtures/benchmark_workload.json"
OUT_ROOT = ROOT / "data/subagent-bench/runs"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def replay_safe_session_id(prefix: str = "bench") -> str:
    # Monotonic+pid suffix keeps IDs stable and replay-safe across rapid reruns.
    return f"{prefix}-{int(time.time() * 1000)}-{os.getpid()}-{time.time_ns() % 1_000_000}"


def ensure_unique_dir(root: Path, session_id: str) -> tuple[str, Path]:
    candidate = session_id
    for n in range(0, 1000):
        sid = candidate if n == 0 else f"{candidate}-r{n}"
        p = root / sid
        if not p.exists():
            p.mkdir(parents=True, exist_ok=False)
            return sid, p
    raise RuntimeError("unable to allocate unique session dir")


def _failed_artifact(task_id: str, run_id: str, mode: str, p: Path, reason: str) -> dict[str, Any]:
    return {
        "taskId": task_id,
        "runId": run_id,
        "mode": mode,
        "status": "error",
        "agentLabel": p.stem,
        "deliverables": [],
        "timingsMs": {"durationMs": 0},
        "tokenUsage": {"total": 0},
        "errors": [reason],
        "sourcePath": str(p),
    }


def _read_artifact_with_retry(task_id: str, run_id: str, mode: str, p: Path, retries: int) -> dict[str, Any]:
    last_err = "unknown"
    for attempt in range(retries + 1):
        try:
            rec = load_json(p)
            if not isinstance(rec, dict):
                raise ValueError("root_not_object")
            rec["taskId"] = task_id
            rec["runId"] = run_id
            rec["sourcePath"] = str(p)
            rec.setdefault("status", "ok")
            rec.setdefault("deliverables", [])
            rec.setdefault("timingsMs", {"durationMs": 0})
            rec.setdefault("tokenUsage", {"total": 0})
            rec.setdefault("errors", [])
            return rec
        except Exception as exc:
            last_err = f"{type(exc).__name__}:{exc}"
            if attempt < retries:
                time.sleep(0.05)
                continue
    return _failed_artifact(task_id, run_id, mode, p, f"load_failed:{last_err}")


def run_mode(task_id: str, run_id: str, mode: str, result_paths: list[Path], retries: int) -> dict[str, Any]:
    records: list[dict[str, Any]] = [
        _read_artifact_with_retry(task_id, run_id, mode, p, retries) for p in result_paths
    ]

    delivered = sum(len(r.get("deliverables", [])) for r in records)
    durations = [int(r.get("timingsMs", {}).get("durationMs", 0)) for r in records]
    tokens = [int(r.get("tokenUsage", {}).get("total", 0)) for r in records]
    failed = [r for r in records if r.get("status") != "ok"]

    status = "ok" if not failed else "degraded"
    return {
        "mode": mode,
        "runId": run_id,
        "status": status,
        "agentCount": len(records),
        "failedAgentCount": len(failed),
        "deliverableCount": delivered,
        "durationMs": sum(durations),
        "avgAgentDurationMs": int(mean(durations)) if durations else 0,
        "tokenTotal": sum(tokens),
        "artifacts": records,
    }


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Deterministic benchmark runner for baseline vs fan-out subagent artifacts")
    p.add_argument("--task-id", default="T293")
    p.add_argument("--workload", default=str(DEFAULT_WORKLOAD))
    p.add_argument("--cycles", type=int, default=2)
    p.add_argument("--out", default=str(OUT_ROOT))
    p.add_argument("--run-id", help="Optional explicit run id. If omitted, replay-safe id is generated.")
    p.add_argument("--retries", type=int, default=1, help="Retries per artifact read (default: 1).")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    workload_path = Path(args.workload).resolve()
    if not workload_path.exists():
        print(f"ERROR workload_missing:{workload_path}")
        return 2

    workload = load_json(workload_path)
    if not isinstance(workload, dict) or "baseline" not in workload or "fanout" not in workload:
        print("ERROR invalid_workload_schema")
        return 2

    out_root = Path(args.out).resolve()
    out_root.mkdir(parents=True, exist_ok=True)

    session_seed = args.run_id.strip() if args.run_id else replay_safe_session_id("bench")
    session_id, session_dir = ensure_unique_dir(out_root, session_seed)

    cycles: list[dict[str, Any]] = []
    for idx in range(1, args.cycles + 1):
        cycle_id = f"{session_id}-c{idx}"
        baseline_paths = [ROOT / p for p in workload["baseline"]]
        fanout_paths = [ROOT / p for p in workload["fanout"]]

        baseline = run_mode(args.task_id, f"{cycle_id}-baseline", "baseline", baseline_paths, retries=max(0, args.retries))
        fanout = run_mode(args.task_id, f"{cycle_id}-fanout", "fanout", fanout_paths, retries=max(0, args.retries))

        # Comparable deliverables gate
        comparable = fanout["deliverableCount"] >= baseline["deliverableCount"]
        speedup = round(baseline["durationMs"] / fanout["durationMs"], 3) if fanout["durationMs"] else None

        cycles.append(
            {
                "cycle": idx,
                "baseline": baseline,
                "fanout": fanout,
                "comparableDeliverables": comparable,
                "speedupVsFanout": speedup,
            }
        )

    speedups = [c["speedupVsFanout"] for c in cycles if c["speedupVsFanout"] is not None]
    summary = {
        "taskId": args.task_id,
        "generatedAtUtc": utc_now(),
        "sessionId": session_id,
        "cycles": len(cycles),
        "allComparable": all(c["comparableDeliverables"] for c in cycles),
        "avgSpeedup": round(mean(speedups), 3) if speedups else None,
        "results": cycles,
    }

    out_file = session_dir / "benchmark_report.json"
    out_file.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"OK session={session_id} cycles={len(cycles)} out={out_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
