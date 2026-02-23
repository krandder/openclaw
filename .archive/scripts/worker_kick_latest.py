#!/usr/bin/env python3
import argparse
import json
from pathlib import Path

ROOT = Path("/home/ubuntu/.openclaw/workspace")
OUTCOMES = ROOT / "data/worker_kick/outcomes.jsonl"


def read_outcomes(limit: int):
    if not OUTCOMES.exists():
        return []
    rows = []
    with OUTCOMES.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    if limit <= 0:
        return rows
    return rows[-limit:]


def main() -> int:
    parser = argparse.ArgumentParser(description="Show latest worker_kick outcomes")
    parser.add_argument("--limit", type=int, default=20, help="max rows to output")
    parser.add_argument("--json", action="store_true", help="emit JSON array")
    args = parser.parse_args()

    rows = read_outcomes(args.limit)
    if args.json:
        print(json.dumps(rows))
    else:
        for row in rows:
            print(json.dumps(row))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
