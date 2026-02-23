#!/usr/bin/env python3
"""Deterministic ops-contract preflight checks.

Checks:
- Required environment variables are present (from process env and optional env file)
- openclaw models status resolves a fully-qualified default model
- fallbacks do not point to providers missing auth

Output contract:
- Print NO_REPLY on pass (quiet mode default)
- Print FAIL lines with actionable reasons on failure
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

OPENCLAW = "/usr/local/bin/openclaw"
REQUIRED_ENV = [
    "TELEGRAM_BOT_TOKEN",
    "OPENCLAW_GATEWAY_TOKEN",
    "VOYAGE_API_KEY",
    "CEREBRAS_API_KEY",
]


def _load_env_file(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.exists():
        return out
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def _run_models_status() -> dict[str, Any]:
    p = subprocess.run(
        [OPENCLAW, "models", "status", "--json"],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=20,
    )
    if p.returncode != 0:
        raise RuntimeError((p.stdout or "").strip() or "openclaw models status failed")
    out = (p.stdout or "").strip()
    s = out.find("{")
    e = out.rfind("}")
    if s < 0 or e <= s:
        raise RuntimeError("models status returned no JSON payload")
    return json.loads(out[s : e + 1])


def main() -> int:
    ap = argparse.ArgumentParser(description="Ops contract preflight checks")
    ap.add_argument("--env-file", default="/etc/openclaw/env")
    ap.add_argument("--quiet", action="store_true", default=True)
    ap.add_argument("--no-quiet", dest="quiet", action="store_false")
    args = ap.parse_args()

    failures: list[str] = []

    file_env = _load_env_file(Path(args.env_file))
    for key in REQUIRED_ENV:
        val = os.environ.get(key) or file_env.get(key)
        if not val:
            failures.append(f"missing_env:{key}")

    try:
        status = _run_models_status()
    except Exception as e:
        failures.append(f"models_status_error:{type(e).__name__}:{e}")
        status = {}

    resolved = str(status.get("resolvedDefault") or status.get("defaultModel") or "").strip()
    if resolved and "/" not in resolved:
        failures.append(f"default_not_fully_qualified:{resolved}")

    missing = status.get("auth", {}).get("missingProvidersInUse") or []
    if isinstance(missing, list) and missing:
        fallbacks = status.get("fallbacks") or []
        if fallbacks:
            failures.append("fallbacks_reference_missing_providers")

    if failures:
        for f in failures:
            print(f"FAIL {f}")
        return 2

    print("NO_REPLY" if args.quiet else "OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
