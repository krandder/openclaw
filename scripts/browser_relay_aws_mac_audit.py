#!/usr/bin/env python3
"""Audits the AWS-hosted Hermes -> Mac Chrome browser relay path.

The audit traces:
1) local AWS CLI path (gateway + browser profile status)
2) optional relay tunnel transport checks
3) optional remote Mac profile checks over SSH
4) tab registration flow (open a URL then confirm it appears via tabs)
5) deterministic evidence capture for reruns
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class StepResult:
    step: str
    command: list[str]
    returncode: int
    ok: bool
    stdout: str
    stderr: str
    duration_ms: int


@dataclass
class AuditResult:
    run_id: str
    hostname: str
    profile: str
    audit_url: str
    checks: Dict[str, Any]
    failures: list[str]
    steps: list[dict[str, Any]]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _hash_payload(obj: Any) -> str:
    blob = json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def _coerce_json(text: str) -> Optional[Any]:
    """Extract the last JSON object/array from output where possible."""
    if not text:
        return None
    candidate = text.strip()
    # direct parse first
    try:
        return json.loads(candidate)
    except Exception:
        pass

    # try extracting the last JSON-looking tail (handles noisy banner text)
    start = None
    for marker in ("{", "["):
        i = candidate.find(marker)
        if i != -1:
            if start is None:
                start = i
            else:
                start = min(start, i)
    if start is None:
        return None

    tail = candidate[start:]
    end = max(tail.rfind("}"), tail.rfind("]"))
    if end <= 0:
        return None
    end += 1
    tail = tail[:end]
    try:
        return json.loads(tail)
    except Exception:
        return None


def _run_command(cmd: list[str], timeout: int) -> StepResult:
    t0 = datetime.now()
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout,
        )
        rc = proc.returncode
        out = proc.stdout or ""
        err = proc.stderr or ""
    except subprocess.TimeoutExpired:
        rc = 124
        out = ""
        err = f"Command timed out after {timeout}s: {' '.join(cmd)}"
    dt = int((datetime.now() - t0).total_seconds() * 1000)
    return StepResult(
        step="",
        command=cmd,
        returncode=rc,
        ok=(rc == 0),
        stdout=out.strip(),
        stderr=err.strip(),
        duration_ms=dt,
    )


def _as_remote(cmd: list[str], remote: Optional[str], remote_shell: str) -> list[str]:
    if not remote:
        return cmd
    # ssh executes a shell command string; quote each token safely.
    payload = " ".join(shlex.quote(c) for c in cmd)
    return [remote_shell, remote, payload]


def _contains_signature(text: str, signature: str) -> bool:
    return signature in (text or "")


def _json_bool(data: Any, *keys: str) -> Optional[bool]:
    cur: Any = data
    for key in keys:
        if not isinstance(cur, dict) or key not in cur:
            return None
        cur = cur[key]
    if isinstance(cur, bool):
        return cur
    if isinstance(cur, str):
        v = cur.strip().lower()
        if v in {"true", "1", "yes"}:
            return True
        if v in {"false", "0", "no"}:
            return False
    return bool(cur)


def _looks_json_bool(data: Any, key: str) -> Optional[bool]:
    for k in (
        key,
        key.replace("-", ""),
    ):
        v = _json_bool(data, k)
        if v is not None:
            return v
    # nested variants
    if isinstance(data, dict):
        for v in data.values():
            b = _json_bool(v, key)
            if isinstance(b, bool):
                return b
    return None


def _extract_tab_count(data: Any) -> Optional[int]:
    if not isinstance(data, list):
        return None
    return len(data)


def _contains_target_url(data: Any, needle: str) -> bool:
    if not isinstance(data, list):
        return False
    lower = needle.lower()
    for row in data:
        if not isinstance(row, dict):
            continue
        url = str(row.get("url") or row.get("urlPattern") or row.get("targetUrl") or "").lower()
        if lower in url:
            return True
    return False


def _run_openclaw_step(
    openclaw_cmd: str,
    side: str,
    profile: str,
    action: list[str],
    remote: Optional[str],
    remote_shell: str,
    timeout: int,
    capture: List[StepResult],
) -> tuple[StepResult, Optional[Any], Dict[str, Any]]:
    cmd = [openclaw_cmd, "browser", "--browser-profile", profile, *action]
    rcmd = _as_remote(cmd, remote, remote_shell)
    step = _run_command(rcmd, timeout)
    step.step = f"{side}:{' '.join(action)}"

    parsed = _coerce_json(step.stdout)
    check: Dict[str, Any] = {
        "step": step.step,
        "command": step.command,
        "returncode": step.returncode,
        "ok": step.ok,
        "duration_ms": step.duration_ms,
    }

    # failure signatures
    sigs: Dict[str, bool] = {
        "config_invalid": "Invalid config" in step.stderr or "Config invalid" in step.stderr or "Config invalid" in step.stdout,
        "token_mismatch": "1008" in step.stderr and "unauthorized" in step.stderr or "1008" in step.stdout and "unauthorized" in step.stdout,
        "socket_not_open": "ENOTFOUND" in step.stderr or "ECONNREFUSED" in step.stderr or "connect ECONNREFUSED" in step.stderr,
        "json_parse_needed": parsed is None,
    }
    check.update(sigs)
    capture.append(step)
    return step, parsed, check


def _run_gateway_status(
    openclaw_cmd: str,
    remote: Optional[str],
    remote_shell: str,
    timeout: int,
    capture: List[StepResult],
) -> tuple[StepResult, Optional[Any], Dict[str, Any]]:
    cmd = [openclaw_cmd, "gateway", "status"]
    rcmd = _as_remote(cmd, remote, remote_shell)
    step = _run_command(rcmd, timeout)
    step.step = "gateway:status"
    parsed = _coerce_json(step.stdout)
    parsed_json = parsed
    check = {
        "step": step.step,
        "command": step.command,
        "returncode": step.returncode,
        "ok": step.ok,
        "config_invalid": "Config invalid" in step.stderr or "Config invalid" in step.stdout,
        "token_mismatch": "1008" in step.stderr and "unauthorized" in step.stderr or "1008" in step.stdout and "unauthorized" in step.stdout,
        "json_parse_needed": parsed is None,
    }
    capture.append(step)
    return step, parsed_json, check


def _build_signature(checks: Dict[str, Any]) -> list[str]:
    out: list[str] = []
    for step, detail in checks.items():
        if not isinstance(detail, dict):
            continue
        if detail.get("critical", False):
            out.append(step)
    return out


def _determine_failures(summary: Dict[str, Any]) -> list[str]:
    failures: list[str] = []
    gw: dict = summary.get("gateway", {})
    if gw.get("status") is None:
        failures.append("missing_gateway_status")
    if gw.get("config_invalid"):
        failures.append("gateway_config_invalid")
    if gw.get("token_mismatch"):
        failures.append("token_mismatch")

    browser = summary.get("browser", {})
    if not browser.get("status_json_ok", False):
        failures.append("browser_status_non_json")
    if browser.get("cdp_ready") is False:
        failures.append("browser_cdp_not_ready")
    if browser.get("has_cdp_url") is False:
        failures.append("browser_missing_cdp_url")

    tabs = summary.get("tabs", {})
    if tabs.get("count") is None:
        failures.append("tabs_not_queryable")
    elif tabs.get("count", 0) == 0:
        failures.append("no_tabs_registered")
    elif tabs.get("audit_tab_found") is False:
        failures.append("audit_tab_not_found")

    if summary.get("tunnel", {}).get("reachable") is False:
        failures.append("tunnel_unreachable")

    return failures


def _score(detail: dict) -> str:
    if "critical" in detail:
        return "critical"
    return "ok" if detail.get("ok") else "fail"


def audit(args: argparse.Namespace) -> AuditResult:
    openclaw_cmd = args.openclaw_cmd
    if shutil.which(openclaw_cmd) is None and not args.remote:
        raise RuntimeError(f"openclaw binary not found on PATH: {openclaw_cmd}")

    capture: list[StepResult] = []

    # Step 1: gateway status on AWS side
    gw_step, gw_json, gw_check = _run_gateway_status(
        openclaw_cmd=openclaw_cmd,
        remote=None,
        remote_shell=args.remote_shell,
        timeout=args.timeout,
        capture=capture,
    )

    # Step 2: open/cloak browser status (AWS side)
    status_step, status_json, status_check = _run_openclaw_step(
        openclaw_cmd=openclaw_cmd,
        side="aws",
        profile=args.profile,
        action=["status", "--json"],
        remote=None,
        remote_shell=args.remote_shell,
        timeout=args.timeout,
        capture=capture,
    )
    cdp_ready = None
    has_cdp_url = None
    if isinstance(status_json, dict):
        cdp_ready = _looks_json_bool(status_json, "cdpReady")
        has_cdp_url = any(
            k in status_json
            for k in ["cdp", "websocket", "cdpUrl", "webSocketDebuggerUrl", "wsUrl"]
        )
        if not has_cdp_url:
            for key in ("url", "cdpUrl", "websocket"):
                has_cdp_url = isinstance(status_json.get(key), str) and status_json.get(key)
                if has_cdp_url:
                    has_cdp_url = True
                    break
            else:
                # some versions nest it
                nested = status_json.get("status")
                if isinstance(nested, dict):
                    has_cdp_url = any(
                        isinstance(v, str)
                        and v.startswith("ws")
                        for v in nested.values()
                    )

    # Step 3: ensure browser started
    start_step, start_json, start_check = _run_openclaw_step(
        openclaw_cmd=openclaw_cmd,
        side="aws",
        profile=args.profile,
        action=["start", "--json"],
        remote=None,
        remote_shell=args.remote_shell,
        timeout=args.timeout,
        capture=capture,
    )

    # Step 4: open audit URL and register a tab
    open_step = None
    tab_step = None
    tab_json = None
    tab_count: Optional[int] = None
    audit_tab_found = False

    if args.register_tab:
        open_step, _, open_check = _run_openclaw_step(
            openclaw_cmd=openclaw_cmd,
            side="aws",
            profile=args.profile,
            action=["open", args.audit_url],
            remote=None,
            remote_shell=args.remote_shell,
            timeout=args.timeout,
            capture=capture,
        )

        tab_step, tab_json, tab_check = _run_openclaw_step(
            openclaw_cmd=openclaw_cmd,
            side="aws",
            profile=args.profile,
            action=["tabs", "--json"],
            remote=None,
            remote_shell=args.remote_shell,
            timeout=args.timeout,
            capture=capture,
        )
        if isinstance(tab_json, list):
            tab_count = _extract_tab_count(tab_json)
            audit_tab_found = _contains_target_url(tab_json, args.audit_url)

    # Step 5: optional direct tunnel probe
    tunnel_ok = None
    tunnel_errors = None
    if args.tunnel_host and args.tunnel_port:
        probe_cmd = [
            "python3",
            "-c",
            (
                "import socket,sys; s=socket.socket(); "
                f"s.settimeout({float(args.tunnel_timeout)}); "
                f"host='{args.tunnel_host}'; port=int('{args.tunnel_port}'); "
                "try: s.connect((host, port)); print('ok'); sys.exit(0)"
                
                "\nexcept Exception as e: print('err',type(e).__name__,e); sys.exit(1)"
            ),
        ]
        tunnel_step = _run_command(probe_cmd, timeout=max(1, int(args.tunnel_timeout * 2) + 1))
        tunnel_step.step = "tunnel:tcp_connect"
        tunnel_step.command = probe_cmd
        capture.append(tunnel_step)
        tunnel_ok = tunnel_step.returncode == 0
        tunnel_errors = (tunnel_step.stderr + "\n" + tunnel_step.stdout).strip()

    # Optional remote Mac checks
    remote_checks = None
    if args.mac_ssh:
        r_gw_step, _, r_gw_check = _run_gateway_status(
            openclaw_cmd=args.remote_openclaw_cmd,
            remote=args.mac_ssh,
            remote_shell=args.remote_shell,
            timeout=args.timeout,
            capture=capture,
        )
        r_status_step, r_status_json, r_status_check = _run_openclaw_step(
            openclaw_cmd=args.remote_openclaw_cmd,
            side="mac",
            profile=args.profile,
            action=["status", "--json"],
            remote=args.mac_ssh,
            remote_shell=args.remote_shell,
            timeout=args.timeout,
            capture=capture,
        )
        remote_checks = {
            "gateway": {
                "step": r_gw_step.step,
                "status": r_gw_step.returncode == 0,
                "json": isinstance(_coerce_json(r_gw_step.stdout), (dict, list)),
            },
            "browser_status": {
                "step": r_status_step.step,
                "status": r_status_step.returncode == 0,
                "json": isinstance(r_status_json, (dict, list)),
                "cdpReady": _looks_json_bool(r_status_json or {}, "cdpReady")
                if isinstance(r_status_json, dict)
                else None,
            },
            "check": r_status_check,
        }

    checks: dict[str, Any] = {
        "gateway": {
            "status": gw_step.returncode == 0,
            "json": isinstance(gw_json, (dict, list)),
            "config_invalid": bool(gw_check.get("config_invalid")),
            "token_mismatch": bool(gw_check.get("token_mismatch")),
        },
        "browser": {
            "status_rc": status_step.returncode,
            "status_json_ok": isinstance(status_json, (dict, list)),
            "cdp_ready": cdp_ready,
            "has_cdp_url": bool(has_cdp_url),
            "status_check": status_check,
        },
        "browser_start": {
            "status": start_step.returncode == 0,
            "json": isinstance(start_json, (dict, list)),
        },
        "open": {
            "attempted": bool(args.register_tab),
            "status": True if open_step is None else open_step.returncode == 0,
            "executed": open_step is not None,
        },
        "tabs": {
            "count": tab_count,
            "audit_tab_found": audit_tab_found,
            "status": True if tab_step is None else tab_step.returncode == 0,
            "json": isinstance(tab_json, list),
        },
        "tunnel": {
            "checked": bool(args.tunnel_host and args.tunnel_port),
            "host": args.tunnel_host,
            "port": args.tunnel_port,
            "reachable": tunnel_ok,
            "error": tunnel_errors,
        },
        "remote_mac": remote_checks,
    }

    # deterministic summary
    summary = AuditResult(
        run_id=_hash_payload({
            "audit_url": args.audit_url,
            "profile": args.profile,
            "register_tab": args.register_tab,
            "remote": args.mac_ssh,
        }),
        hostname=os.uname().nodename,
        profile=args.profile,
        audit_url=args.audit_url,
        checks=checks,
        failures=_determine_failures(checks),
        steps=[asdict(s) for s in capture],
    )

    # Keep a stable fingerprint for downstream evidence files.
    summary.checks["evidence_fingerprint"] = _hash_payload(summary.steps)
    summary.checks["generated_at"] = now_iso()

    if len(summary.failures) == 0 and all(step.returncode == 0 for step in capture if step.step):
        checks["overall"] = "ok"
    elif len(summary.failures) == 0:
        checks["overall"] = "partial"
    else:
        checks["overall"] = "failed"

    return summary


def main() -> int:
    ap = argparse.ArgumentParser(description="Audit AWS↔Mac browser relay readiness")
    ap.add_argument("--profile", default="chrome")
    ap.add_argument("--audit-url", default="https://example.com")
    ap.add_argument("--openclaw-cmd", default="openclaw")
    ap.add_argument("--timeout", type=int, default=20)
    ap.add_argument("--register-tab", action="store_true", default=True)
    ap.add_argument("--no-register-tab", action="store_false", dest="register_tab")

    ap.add_argument("--tunnel-host", default=None)
    ap.add_argument("--tunnel-port", type=int, default=None)
    ap.add_argument("--tunnel-timeout", type=float, default=2.0)

    ap.add_argument("--mac-ssh", default=None, help="SSH target for Mac host e.g. user@host")
    ap.add_argument("--remote-openclaw-cmd", default="openclaw")
    ap.add_argument("--remote-shell", default="ssh")

    ap.add_argument("--evidence-path", default=None)
    ap.add_argument("--evidence-dir", default="/tmp/openclaw-browser-relay-audit")
    ap.add_argument("--pretty", action="store_true")

    args = ap.parse_args()

    if args.tunnel_port is not None and not args.tunnel_host:
        return (
            print("--tunnel-port requires --tunnel-host", file=sys.stderr),
            2,
        )[1]

    try:
        res = audit(args)
    except Exception as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    payload = {
        "run_id": res.run_id,
        "generated_at": now_iso(),
        "hostname": res.hostname,
        "profile": res.profile,
        "audit_url": res.audit_url,
        "checks": res.checks,
        "failures": res.failures,
        "steps": res.steps,
    }

    if args.evidence_path:
        evidence_path = Path(args.evidence_path)
    else:
        evidence_dir = Path(args.evidence_dir)
        evidence_dir.mkdir(parents=True, exist_ok=True)
        evidence_path = evidence_dir / f"browser-relay-audit-{res.run_id[:16]}.json"

    evidence_path.write_text(
        json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    payload["evidence_path"] = str(evidence_path)

    if args.pretty:
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        print(json.dumps(payload))

    return 0 if res.checks.get("overall") == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(main())
