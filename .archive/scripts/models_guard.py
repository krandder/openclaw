#!/usr/bin/env python3
"""models_guard.py

Deterministically validate OpenClaw model configuration and optionally repair
common misconfigurations that can stall cron jobs (for example, unknown models
or fallbacks pointing at missing providers).

Design goals:
- No LLM calls.
- Safe to run frequently.
- Quiet by default: prints NO_REPLY when no action is needed.

Instance policy (Hermes AWS):
- Preferred provider: openai-codex
- Preferred default model: openai-codex/gpt-5.3-codex
- If any configured fallbacks use providers that are missing auth, clear the
  fallback list (fail-open on the primary model rather than failing closed).

Usage:
  python3 scripts/models_guard.py [--apply] [--quiet]

Exit codes:
  0: ok
  2: error
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from typing import Any

OPENCLAW = "/usr/local/bin/openclaw"

PREFERRED_DEFAULT = "openai-codex/gpt-5.3-codex"
PREFERRED_PROVIDER = "openai-codex"


def _run_json(argv: list[str], *, timeout_s: float) -> dict[str, Any]:
    p = subprocess.run(
        argv,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=timeout_s,
    )
    out = (p.stdout or "").strip()
    if p.returncode != 0:
        raise RuntimeError(out or f"command failed: {" ".join(argv)}")

    # Be robust to warning lines: parse the last JSON object in output.
    start = out.find("{")
    end = out.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise RuntimeError("no json in output")
    return json.loads(out[start : end + 1])


def _provider_available(status: dict[str, Any], provider: str) -> bool:
    auth = status.get("auth") or {}
    providers = auth.get("providers") or []
    for p in providers:
        if p.get("provider") != provider:
            continue
        prof = p.get("profiles") or {}
        try:
            return int(prof.get("count") or 0) > 0
        except Exception:
            return False
    return False


def _repair(*, apply: bool) -> str | None:
    status = _run_json([OPENCLAW, "models", "status", "--json"], timeout_s=15.0)

    resolved = str(status.get("resolvedDefault") or status.get("defaultModel") or "").strip()
    default_model = str(status.get("defaultModel") or "").strip()

    fallbacks = status.get("fallbacks") or []
    if not isinstance(fallbacks, list):
        fallbacks = []

    missing = (status.get("auth") or {}).get("missingProvidersInUse") or []
    if not isinstance(missing, list):
        missing = []

    openai_ok = _provider_available(status, PREFERRED_PROVIDER)

    changes: list[str] = []

    # If any missing provider is in use and fallbacks are configured, clear them.
    if missing and fallbacks:
        changes.append("clear_fallbacks")
        if apply:
            subprocess.run([OPENCLAW, "models", "fallbacks", "clear"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # If the resolved default is on a missing provider, force it back to the preferred provider.
    provider = resolved.split("/", 1)[0] if "/" in resolved else ""
    if openai_ok and provider and provider in set(str(x) for x in missing):
        if resolved != PREFERRED_DEFAULT:
            changes.append(f"set_default={PREFERRED_DEFAULT}")
            if apply:
                subprocess.run([OPENCLAW, "models", "set", PREFERRED_DEFAULT], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # If the configured default model is providerless, avoid implicit provider fallback.
    if openai_ok and default_model and "/" not in default_model:
        if resolved.startswith("anthropic/") and resolved != PREFERRED_DEFAULT:
            changes.append(f"set_default={PREFERRED_DEFAULT}")
            if apply:
                subprocess.run([OPENCLAW, "models", "set", PREFERRED_DEFAULT], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    if not changes:
        return None

    prefix = "REPAIRED" if apply else "WOULD_REPAIR"
    return prefix + " " + " ".join(changes)


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate and repair OpenClaw model config")
    ap.add_argument("--apply", action="store_true", help="Apply repairs")
    ap.add_argument("--quiet", action="store_true", help="Print NO_REPLY when no changes")
    args = ap.parse_args()

    try:
        note = _repair(apply=bool(args.apply))
    except Exception as e:
        sys.stderr.write(f"ERROR models_guard: {type(e).__name__}: {e}\n")
        return 2

    if note is None:
        print("NO_REPLY" if args.quiet else "OK")
        return 0

    print(note)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
