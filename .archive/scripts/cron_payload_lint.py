#!/usr/bin/env python3
"""Lint enabled cron payloads for contract drift.

Why: cron jobs are often configured as free-form instructions. When scripts or
flags drift, jobs can silently degrade or repeatedly error.

This linter is intentionally shallow and safe:
- It does not execute payload commands.
- It validates referenced script paths exist.
- It checks a few known contracts (rate_limit/outbound_dedup/safe_mode_guard).
- It validates enabled agentTurn model overrides and basic auth viability.

Exit codes:
- 0: no FAIL findings
- 1: FAIL findings present
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

WORKSPACE = Path(__file__).resolve().parents[1]
DEFAULT_JOBS = Path("/home/ubuntu/.openclaw/cron/jobs.json")

PY_SCRIPT_RE = re.compile(r"\bpython3\s+(?P<path>/\S+?\.py)\b")
MODEL_FQ_RE = re.compile(r"^[a-z0-9][a-z0-9-]*/[^\s/]+$", re.IGNORECASE)


@dataclass
class Finding:
    level: str  # OK|WARN|FAIL
    job_id: str
    job_name: str
    message: str


def load_jobs(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    jobs = data.get("jobs", data)
    if not isinstance(jobs, list):
        raise ValueError("unexpected jobs.json format")
    return jobs


def _load_models_status() -> dict[str, Any] | None:
    try:
        p = subprocess.run(
            ["/usr/local/bin/openclaw", "models", "status", "--json"],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=12,
        )
    except Exception:
        return None

    out = (p.stdout or "").strip()
    start = out.find("{")
    end = out.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        return json.loads(out[start : end + 1])
    except Exception:
        return None


def _provider_has_auth(models_status: dict[str, Any] | None, provider: str) -> bool | None:
    if not models_status:
        return None
    auth = models_status.get("auth") or {}
    providers = auth.get("providers") or []
    if not isinstance(providers, list):
        return None

    provider = provider.strip().lower()
    for pr in providers:
        p = str(pr.get("provider") or "").strip().lower()
        if p != provider:
            continue
        eff = pr.get("effective") or {}
        kind = str(eff.get("kind") or "").strip().lower()
        if kind and kind not in {"missing", "none", "null", "unknown"}:
            return True
        return False

    return False


def lint_job(job: dict[str, Any], models_status: dict[str, Any] | None) -> list[Finding]:
    out: list[Finding] = []
    job_id = str(job.get("id"))
    job_name = str(job.get("name") or "")

    payload = job.get("payload") or {}
    text = ""
    payload_kind = ""
    payload_model = ""
    if isinstance(payload, dict):
        payload_kind = str(payload.get("kind") or "").strip()
        payload_model = str(payload.get("model") or "").strip()
        if payload_kind == "agentTurn":
            text = str(payload.get("message") or "")
        elif payload_kind == "systemEvent":
            text = str(payload.get("text") or "")

    # Script existence
    scripts = [m.group("path") for m in PY_SCRIPT_RE.finditer(text)]
    for sp in scripts:
        p = Path(sp)
        if not p.exists():
            out.append(Finding("FAIL", job_id, job_name, f"missing script: {sp}"))

    # Known contract checks
    if "rate_limit.py" in text:
        if "--max-per-hour" in text:
            out.append(Finding("FAIL", job_id, job_name, "rate_limit.py uses deprecated --max-per-hour"))
        if "--max" not in text or "--per-seconds" not in text:
            out.append(Finding("FAIL", job_id, job_name, "rate_limit.py missing required --max/--per-seconds"))

    if "outbound_dedup.py" in text:
        if "--job" not in text:
            out.append(Finding("FAIL", job_id, job_name, "outbound_dedup.py missing --job"))

    if "safe_mode_guard.py" in text:
        # Best practice: wrapper form avoids LLM parsing; task worker is a special case (it is not a single command).
        if job_id != "a79546d4-b303-4bf5-938b-b972a6b2ebeb" and "safe_mode_guard.py --" not in text:
            out.append(Finding("WARN", job_id, job_name, "safe_mode_guard.py present but not used in wrapper mode (-- <cmd>)"))

    # Delivery invariant: silent jobs must not carry target fields.
    delivery = job.get("delivery") if isinstance(job, dict) else None
    if isinstance(delivery, dict) and str(delivery.get("mode") or "").strip().lower() == "none":
        bad = [k for k in ("channel", "to", "threadId") if delivery.get(k) not in (None, "")]
        if bad:
            bad_fields = ", ".join(bad)
            out.append(
                Finding(
                    "FAIL",
                    job_id,
                    job_name,
                    f"delivery.mode=none forbids target fields ({bad_fields}); remove them to prevent announce retry/config drift",
                )
            )

    # AgentTurn model/auth checks
    if payload_kind == "agentTurn":
        if not payload_model:
            out.append(
                Finding(
                    "FAIL",
                    job_id,
                    job_name,
                    "missing payload.model for enabled agentTurn job (set provider/model; check `openclaw models status` and run `python3 scripts/models_guard.py --apply`).",
                )
            )
        else:
            if not MODEL_FQ_RE.match(payload_model):
                out.append(
                    Finding(
                        "WARN",
                        job_id,
                        job_name,
                        f"payload.model appears providerless/non-qualified: {payload_model!r} (prefer provider/model; check `openclaw models status`).",
                    )
                )
            if "/" in payload_model:
                provider = payload_model.split("/", 1)[0].strip().lower()
                has_auth = _provider_has_auth(models_status, provider)
                if has_auth is False:
                    out.append(
                        Finding(
                            "WARN",
                            job_id,
                            job_name,
                            f"provider {provider!r} may lack usable auth for payload.model={payload_model!r} (check `openclaw models status`; repair with `python3 scripts/models_guard.py --apply`).",
                        )
                    )

    if not out:
        out.append(Finding("OK", job_id, job_name, "ok"))

    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Lint enabled cron payloads")
    ap.add_argument("--jobs", default=str(DEFAULT_JOBS))
    args = ap.parse_args()

    jobs_path = Path(args.jobs)
    jobs = load_jobs(jobs_path)
    models_status = _load_models_status()

    findings: list[Finding] = []
    for j in jobs:
        if not j.get("enabled"):
            continue
        findings.extend(lint_job(j, models_status))

    # Print grouped by severity.
    order = {"FAIL": 0, "WARN": 1, "OK": 2}
    findings.sort(key=lambda f: (order.get(f.level, 9), f.job_id, f.message))

    fail = [f for f in findings if f.level == "FAIL"]
    warn = [f for f in findings if f.level == "WARN"]

    for f in findings:
        if f.level == "OK":
            continue
        print(f"{f.level} {f.job_id} {f.job_name}: {f.message}")

    print(f"summary enabled_jobs={len({j.get('id') for j in jobs if j.get('enabled')})} fail={len(fail)} warn={len(warn)}")
    return 1 if fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
