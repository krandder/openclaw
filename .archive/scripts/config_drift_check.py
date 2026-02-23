#!/usr/bin/env python3
import argparse
import json
import os
import sys
from pathlib import Path

CANONICAL_PATH = Path("/home/ubuntu/.openclaw/workspace/openclaw-config/openclaw.json5")
BASE_PATH = Path("/home/ubuntu/.openclaw/workspace/openclaw-config/base.json5")
ENV_PATH = Path("/home/ubuntu/.openclaw/workspace/openclaw-config/env/prod.json5")
RUNTIME_FALLBACK = Path.home() / ".openclaw/openclaw.json"


def parse_json5(path: Path):
    text = path.read_text()
    lines = text.splitlines()
    while lines and lines[0].lstrip().startswith("//"):
        lines.pop(0)
    return json.loads("\n".join(lines))


def deep_merge(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        out = dict(a)
        for k, v in b.items():
            out[k] = deep_merge(out[k], v) if k in out else v
        return out
    return b


def parse_runtime(path: Path):
    text = path.read_text()
    if path.suffix == ".json5":
        return parse_json5(path)
    return json.loads(text)


def main():
    ap = argparse.ArgumentParser(description="Warn when runtime OpenClaw config drifts from repo-managed config")
    ap.add_argument("--strict", action="store_true", help="exit 1 on any drift")
    args = ap.parse_args()

    runtime_path = Path(os.environ.get("OPENCLAW_CONFIG_PATH", str(RUNTIME_FALLBACK))).expanduser()

    findings = []

    if not CANONICAL_PATH.exists() or not BASE_PATH.exists() or not ENV_PATH.exists():
        findings.append("DRIFT_MISSING_CANONICAL_CONFIG")
    if not runtime_path.exists():
        findings.append(f"DRIFT_RUNTIME_PATH_MISSING path={runtime_path}")

    composed = None
    runtime_obj = None

    if not findings:
        try:
            composed = deep_merge(parse_json5(BASE_PATH), parse_json5(ENV_PATH))
        except Exception as e:
            findings.append(f"DRIFT_COMPOSE_ERROR error={e}")

        try:
            runtime_obj = parse_runtime(runtime_path)
        except Exception as e:
            findings.append(f"DRIFT_RUNTIME_PARSE_ERROR path={runtime_path} error={e}")

    if composed is not None and runtime_obj is not None and composed != runtime_obj:
        findings.append("DRIFT_CONTENT_MISMATCH composed_base+env != runtime_config")

    if runtime_path.resolve() != CANONICAL_PATH.resolve():
        findings.append(f"DRIFT_PATH runtime={runtime_path} canonical={CANONICAL_PATH}")

    if findings:
        print("; ".join(findings))
        sys.exit(1 if args.strict else 0)

    print("NO_REPLY")


if __name__ == "__main__":
    main()
