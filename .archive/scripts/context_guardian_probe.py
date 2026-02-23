#!/usr/bin/env python3
"""Context Guardian v2 — Probe helper

Purpose:
  Derive a sessionKey and token usage from on-disk OpenClaw session stores, then
  call scripts/context_guardian.py check.

Why:
  Many crons/entrypoints don't easily know their session JSONL path. This probe
  supports the common case: check the main orchestrator session
  (Telegram-facing) before doing heavy work.

Key design change (2026-02-15):
  We prefer *token usage metadata* (totalTokens/contextTokens) from the session
  store over JSONL file size heuristics, because the JSONL transcript includes
  tool output and historical text that may not be in the active model context.

Typical usage:
  scripts/context_guardian_probe.py orchestrator-main

Exit codes:
  0: ok (including NO_REPLY)
  2: invalid args
  3: missing session store
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from typing import Any, Dict


WORKSPACE = "/home/ubuntu/.openclaw/workspace"
ORCH_SESS_DIR = "/home/ubuntu/.openclaw/agents/orchestrator/sessions"

CACHE_PATH = os.path.join(WORKSPACE, "data", "cache", "context_guardian_probe_orchestrator_main.json")
CACHE_TTL_S = 90

LEVELS = ("CLEAR", "WARN", "COMPACT", "EMERGENCY")


def _load_json(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _cache_get(path: str, ttl_s: int) -> str | None:
    try:
        st = os.stat(path)
    except FileNotFoundError:
        return None
    except Exception:
        return None

    age_s = time.time() - st.st_mtime
    if age_s < 0 or age_s > ttl_s:
        return None

    try:
        obj = _load_json(path)
        out = obj.get("stdout")
        if isinstance(out, str):
            return out
    except Exception:
        return None
    return None


def _cache_set(path: str, stdout: str) -> None:
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"stdout": stdout, "updatedAt": int(time.time())}, f, indent=2)
            f.write("\n")
        os.replace(tmp, path)
    except Exception:
        return


def _classify(token_estimate: int, context_tokens: int) -> str:
    if context_tokens <= 0:
        return "CLEAR"
    ratio = token_estimate / context_tokens
    if ratio > 0.90:
        return "EMERGENCY"
    if ratio > 0.75:
        return "COMPACT"
    if ratio > 0.60:
        return "WARN"
    return "CLEAR"


def _annotate_probe_output(
    raw_output: str,
    *,
    source: str,
    confidence: str,
    token_estimate: int | None,
    context_tokens: int,
) -> str:
    out = (raw_output or "").strip()
    if not out or out == "NO_REPLY":
        return out or "NO_REPLY"

    first, _, remainder = out.partition(" ")
    if first not in LEVELS:
        return out

    level = first
    sanity_adjusted = False
    if source == "token_metadata" and isinstance(token_estimate, int) and context_tokens > 0:
        expected = _classify(token_estimate, context_tokens)
        if level == "EMERGENCY" and expected != "EMERGENCY":
            # Sanity gate: never escalate to EMERGENCY if metadata-derived ratio
            # is below emergency threshold. This avoids transcript-size artifacts.
            level = expected
            sanity_adjusted = True

    parts = [level]
    if remainder:
        parts.append(remainder)
    parts.extend([
        f"source={source}",
        f"confidence={confidence}",
        f"sanityAdjusted={str(sanity_adjusted).lower()}",
    ])
    return " ".join(parts)


def _load_probe_fixture(path: str) -> tuple[Dict[str, Any], str]:
    obj = _load_json(path)
    if not isinstance(obj, dict):
        raise ValueError("fixture must be an object")
    meta = obj.get("meta")
    output = obj.get("output")
    if not isinstance(meta, dict) or not isinstance(output, str):
        raise ValueError("fixture requires object fields: meta, output")
    return meta, output


def cmd_orchestrator_main(args: argparse.Namespace) -> int:
    if args.cache and not args.quiet:
        cached = _cache_get(CACHE_PATH, CACHE_TTL_S)
        if cached is not None:
            sys.stdout.write(cached)
            if not cached.endswith("\n"):
                sys.stdout.write("\n")
            return 0

    if args.fixture:
        meta, fixture_output = _load_probe_fixture(args.fixture)
    else:
        sessions_json = os.path.join(ORCH_SESS_DIR, "sessions.json")
        if not os.path.exists(sessions_json):
            print(f"ERROR missing_sessions_json path={sessions_json}", file=sys.stderr)
            return 3
        data = _load_json(sessions_json)
        meta = data.get("agent:orchestrator:main")
        fixture_output = ""

    if not isinstance(meta, dict) or not meta.get("sessionId"):
        print("ERROR missing_agent_orchestrator_main_session", file=sys.stderr)
        return 3

    session_key = str(meta["sessionId"])

    token_est = meta.get("totalTokens")
    if not isinstance(token_est, int) and token_est is not None:
        try:
            token_est = int(token_est)
        except Exception:
            token_est = None

    context_tokens = meta.get("contextTokens")
    if not isinstance(context_tokens, int) and context_tokens is not None:
        try:
            context_tokens = int(context_tokens)
        except Exception:
            context_tokens = None
    if context_tokens is None:
        context_tokens = int(args.context_tokens)

    total_tokens_fresh = bool(meta.get("totalTokensFresh", False))

    history_chars = None
    jsonl_path = os.path.join(ORCH_SESS_DIR, f"{session_key}.jsonl")
    if os.path.exists(jsonl_path):
        try:
            history_chars = os.path.getsize(jsonl_path)
        except Exception:
            history_chars = None

    source = "token_metadata" if isinstance(token_est, int) else "heuristic"
    confidence = "high" if (source == "token_metadata" and total_tokens_fresh) else ("medium" if source == "token_metadata" else "low")

    if args.fixture:
        out = fixture_output
        rc = 0
    else:
        cg = os.path.join(WORKSPACE, "scripts", "context_guardian.py")
        argv = [
            cg,
            "check",
            "--session-key",
            session_key,
            "--context-tokens",
            str(context_tokens),
        ]

        if isinstance(history_chars, int):
            argv += ["--history-chars", str(history_chars)]

        if isinstance(token_est, int):
            argv += ["--token-estimate", str(token_est)]

        if args.quiet:
            argv.append("--quiet")

        try:
            p = subprocess.run(argv, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=5)
        except Exception as e:
            print(f"ERROR probe_failed {type(e).__name__}: {e}", file=sys.stderr)
            return 2

        out = p.stdout or ""
        rc = int(p.returncode)

    out = _annotate_probe_output(
        out,
        source=source,
        confidence=confidence,
        token_estimate=token_est if isinstance(token_est, int) else None,
        context_tokens=int(context_tokens),
    )

    if args.cache and not args.quiet:
        _cache_set(CACHE_PATH, out)

    sys.stdout.write(out)
    if not out.endswith("\n"):
        sys.stdout.write("\n")
    return rc


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)

    om = sub.add_parser(
        "orchestrator-main",
        help="Probe the Telegram-facing agent:orchestrator:main session",
    )
    om.add_argument(
        "--context-tokens",
        type=int,
        default=128000,
        help="Fallback context window if not found in sessions.json",
    )
    om.add_argument("--quiet", action="store_true")
    om.add_argument("--no-cache", dest="cache", action="store_false", help="Disable short TTL cache")
    om.add_argument(
        "--fixture",
        help="Optional JSON fixture (self-test) with keys {meta, output}; bypasses subprocess call",
    )
    om.set_defaults(cache=True)
    om.set_defaults(func=cmd_orchestrator_main)

    return p


def main() -> int:
    args = build_parser().parse_args()
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
