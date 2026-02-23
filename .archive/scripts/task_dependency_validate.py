#!/usr/bin/env python3
"""Minimal Taskmaster dependency validator.

Checks only the bare minimum needed before enabling parallelization:
1) every dependency id exists
2) no self-dependency
3) no dependency cycles

Exit codes:
- 0: valid
- 1: invalid graph
- 2: read/parse error
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

DEFAULT_TASKS = Path("/home/ubuntu/.openclaw/workspace/.taskmaster/tasks/tasks.json")


def _normalize_deps(task: dict[str, Any]) -> list[int]:
    deps = task.get("dependsOn")
    if deps is None:
        deps = task.get("dependencies")
    if not isinstance(deps, list):
        return []
    out: list[int] = []
    for d in deps:
        try:
            out.append(int(d))
        except Exception:
            # invalid dependency token handled as missing later
            out.append(-10**9)
    return out


def _find_cycle(graph: dict[int, list[int]]) -> list[int] | None:
    WHITE, GRAY, BLACK = 0, 1, 2
    color: dict[int, int] = {k: WHITE for k in graph}
    stack: list[int] = []

    def dfs(u: int) -> list[int] | None:
        color[u] = GRAY
        stack.append(u)
        for v in graph.get(u, []):
            if v not in graph:
                continue
            if color[v] == WHITE:
                cyc = dfs(v)
                if cyc:
                    return cyc
            elif color[v] == GRAY:
                i = stack.index(v)
                return stack[i:] + [v]
        stack.pop()
        color[u] = BLACK
        return None

    for n in graph:
        if color[n] == WHITE:
            cyc = dfs(n)
            if cyc:
                return cyc
    return None


def validate(tasks: list[dict[str, Any]]) -> list[str]:
    errors: list[str] = []
    by_id: dict[int, dict[str, Any]] = {}
    for t in tasks:
        if not isinstance(t, dict):
            continue
        tid = t.get("id")
        if not isinstance(tid, int):
            continue
        by_id[tid] = t

    graph: dict[int, list[int]] = {}
    for tid, t in by_id.items():
        deps = _normalize_deps(t)
        graph[tid] = deps
        for d in deps:
            if d == tid:
                errors.append(f"T{tid}: self dependency")
            if d not in by_id:
                errors.append(f"T{tid}: missing dependency T{d}")

    cyc = _find_cycle(graph)
    if cyc:
        pretty = " -> ".join(f"T{x}" for x in cyc)
        errors.append(f"dependency cycle: {pretty}")

    return errors


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate minimal Taskmaster dependency graph")
    ap.add_argument("--tasks", default=str(DEFAULT_TASKS), help="tasks.json path")
    ap.add_argument("--quiet", action="store_true", help="print nothing, use exit code only")
    args = ap.parse_args()

    try:
        obj = json.loads(Path(args.tasks).read_text(encoding="utf-8"))
        tasks = (obj.get("master") or {}).get("tasks") or []
        if not isinstance(tasks, list):
            if not args.quiet:
                print("invalid tasks payload: master.tasks not a list")
            return 2
    except Exception as e:
        if not args.quiet:
            print(f"read error: {type(e).__name__}: {e}")
        return 2

    errors = validate(tasks)
    if errors:
        if not args.quiet:
            for e in errors[:50]:
                print(e)
            if len(errors) > 50:
                print(f"... and {len(errors)-50} more")
        return 1

    if not args.quiet:
        print("OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
