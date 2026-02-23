#!/usr/bin/env python3
"""Inspect GitHub Actions failures for a PR URL using gh CLI.

Usage:
  python3 scripts/github_ci_failure_inspect.py https://github.com/OWNER/REPO/pull/123
"""
from __future__ import annotations
import json
import os
import re
import subprocess
import sys
from typing import Any


def run(cmd: list[str]) -> str:
    p = subprocess.run(cmd, text=True, capture_output=True)
    if p.returncode != 0:
        raise RuntimeError(f"Command failed: {' '.join(cmd)}\n{p.stderr.strip()}")
    return p.stdout


def ensure_gh_auth() -> None:
    """Fail fast with actionable guidance when gh auth is unavailable."""
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token and len(token.strip()) < 20:
        raise RuntimeError("GITHUB_TOKEN/GH_TOKEN appears malformed (too short).")
    p = subprocess.run(["gh", "auth", "status"], text=True, capture_output=True)
    if p.returncode != 0:
        msg = p.stderr.strip() or p.stdout.strip() or "unknown gh auth error"
        raise RuntimeError(
            "GitHub auth is not ready. Run `gh auth login` (preferred) or set GH_TOKEN/GITHUB_TOKEN with least-privilege scope. "
            f"Details: {msg}"
        )


def sanitize_excerpt(text: str) -> str:
    """Mask obvious secret patterns before returning excerpts."""
    masked = text
    patterns = [
        (r"gh[pousr]_[A-Za-z0-9_]{20,}", "gh***"),
        (r"github_pat_[A-Za-z0-9_]{20,}", "github_pat_***"),
        (r"AKIA[0-9A-Z]{16}", "AKIA***"),
        (r"-----BEGIN [A-Z ]+PRIVATE KEY-----", "[REDACTED_PRIVATE_KEY_BEGIN]"),
        (r"(?i)(token|secret|password|passwd)\s*[:=]\s*[^\s\"']+", r"\1=[REDACTED]"),
    ]
    for pat, repl in patterns:
        masked = re.sub(pat, repl, masked)
    return masked


def parse_pr(pr_url: str) -> tuple[str, int]:
    m = re.match(r"https://github\.com/([^/]+/[^/]+)/pull/(\d+)", pr_url.strip())
    if not m:
        raise ValueError("Expected PR URL like https://github.com/OWNER/REPO/pull/123")
    return m.group(1), int(m.group(2))


def first_error_excerpt(log_text: str, max_lines: int = 12) -> str:
    lines = log_text.splitlines()
    patterns = [r"\berror\b", r"\bexception\b", r"\bfailed\b", r"\btraceback\b", r"\bpanic\b"]
    idx = None
    for i, line in enumerate(lines):
        low = line.lower()
        if any(re.search(p, low) for p in patterns):
            idx = i
            break
    if idx is None:
        return "\n".join(lines[:max_lines]).strip()
    start = max(0, idx - 2)
    return "\n".join(lines[start : start + max_lines]).strip()


def suggest_patch_hints(excerpt: str) -> list[str]:
    low = excerpt.lower()
    hints: list[str] = []
    if "forge fmt" in low or "fmt" in low and "forge" in low:
        hints.append("Formatting check failed: run `forge fmt` in the repo, commit formatting changes, and push.")
    if "forge test" in low or "test failed" in low or "assert" in low:
        hints.append("Test failure: run `forge test -vvv` locally, reproduce the exact failing test, then patch only the failing behavior.")
    if "solc" in low or "compil" in low or "parsererror" in low:
        hints.append("Compile error: run `forge build` locally and fix syntax/import/remapping mismatches before re-running CI.")
    if "submodule" in low or "no such file or directory" in low or "openzeppelin" in low:
        hints.append("Dependency/bootstrap issue: run `git submodule update --init --recursive` and project bootstrap script, then re-run build/tests.")
    if "permission denied" in low or "not found" in low and "gh" in low:
        hints.append("CI environment/tooling issue: verify required tool install/auth in workflow and pin setup steps explicitly.")
    if not hints:
        hints.append("Inspect the failing step command from the run URL, reproduce locally, and submit a minimal fix scoped to that failure.")
    return hints[:3]


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__.strip())
        return 2
    repo, pr_number = parse_pr(sys.argv[1])
    ensure_gh_auth()

    pr_json = json.loads(
        run(["gh", "pr", "view", str(pr_number), "--repo", repo, "--json", "headRefName,headRefOid,title,url"]) or "{}"
    )
    head = pr_json.get("headRefName")
    head_sha = pr_json.get("headRefOid")

    checks_raw = run([
        "gh",
        "api",
        f"repos/{repo}/commits/{head_sha}/check-runs",
        "--jq",
        ".check_runs[] | {name: .name, state: (.conclusion // .status), link: .html_url, workflow: .app.slug}",
    ])
    checks = [json.loads(line) for line in checks_raw.splitlines() if line.strip()]
    failing = [c for c in checks if str(c.get("state", "")).lower() in {"failure", "error", "timed_out", "cancelled", "action_required"}]

    result: dict[str, Any] = {
        "repo": repo,
        "pr": pr_number,
        "prUrl": pr_json.get("url"),
        "title": pr_json.get("title"),
        "headRefName": head,
        "failedChecks": [],
        "summary": "",
        "nextSteps": [],
    }

    if not failing:
        result["summary"] = "No failing checks found on this PR."
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    runs = json.loads(
        run([
            "gh",
            "run",
            "list",
            "--repo",
            repo,
            "--branch",
            head,
            "--limit",
            "50",
            "--json",
            "databaseId,status,conclusion,name,url,workflowName,headBranch",
        ])
        or "[]"
    )

    for chk in failing:
        name = chk.get("name")
        link = str(chk.get("link") or "")
        m = re.search(r"/runs/(\d+)", link)
        run_match = None
        if m:
            rid = int(m.group(1))
            run_match = next((r for r in runs if int(r.get("databaseId", -1)) == rid), None)
        if not run_match:
            run_match = next((r for r in runs if (r.get("name") == name or r.get("workflowName") == chk.get("workflow")) and r.get("conclusion") == "failure"), None)
        item: dict[str, Any] = {
            "name": name,
            "state": chk.get("state"),
            "workflow": chk.get("workflow"),
            "link": chk.get("link"),
            "errorExcerpt": "",
            "patchHints": [],
        }
        if run_match:
            rid = str(run_match["databaseId"])
            item["runId"] = rid
            item["runUrl"] = run_match.get("url")
            try:
                log = run(["gh", "run", "view", rid, "--repo", repo, "--log-failed"])
                excerpt = first_error_excerpt(log)
                if not excerpt:
                    log = run(["gh", "run", "view", rid, "--repo", repo, "--log"])
                    excerpt = first_error_excerpt(log)
                item["errorExcerpt"] = sanitize_excerpt(excerpt or "")
                item["patchHints"] = suggest_patch_hints(item["errorExcerpt"])
                if item["errorExcerpt"]:
                    result["failedChecks"].append(item)
                    continue
            except Exception:
                # Fall back to job metadata below.
                pass

            try:
                run_meta = json.loads(
                    run([
                        "gh",
                        "run",
                        "view",
                        rid,
                        "--repo",
                        repo,
                        "--json",
                        "jobs,name,conclusion,url",
                    ])
                    or "{}"
                )
                jobs = run_meta.get("jobs") or []
                failed_jobs = [j for j in jobs if str(j.get("conclusion", "")).lower() in {"failure", "timed_out", "cancelled", "action_required", "startup_failure"}]
                failed_steps: list[str] = []
                for job in failed_jobs:
                    for step in (job.get("steps") or []):
                        if str(step.get("conclusion", "")).lower() in {"failure", "timed_out", "cancelled", "action_required", "startup_failure"}:
                            failed_steps.append(f"{job.get('name')}: step '{step.get('name')}' failed")
                if failed_steps:
                    item["errorExcerpt"] = sanitize_excerpt("; ".join(failed_steps[:3]))
                elif failed_jobs:
                    item["errorExcerpt"] = sanitize_excerpt(
                        "Failed job(s): " + ", ".join(str(j.get("name") or "unknown") for j in failed_jobs[:3])
                    )
                else:
                    item["errorExcerpt"] = "Failed log excerpt unavailable (possibly expired/restricted); open runUrl for full context."
            except Exception as e:
                item["errorExcerpt"] = f"Unable to fetch failed logs or job metadata: {e}"
        item["patchHints"] = suggest_patch_hints(item.get("errorExcerpt", ""))
        result["failedChecks"].append(item)

    top = result["failedChecks"][0]
    result["summary"] = f"{len(result['failedChecks'])} failing check(s). Most actionable failure: {top.get('name')}"
    top_hints = top.get("patchHints") or []
    result["nextSteps"] = [
        "Reproduce the failing step locally with the same command shown in errorExcerpt.",
        *( [f"Patch hint: {top_hints[0]}"] if top_hints else [] ),
        "Apply a focused fix in the PR branch and push.",
        "Re-run failed jobs via `gh run rerun <run-id> --failed` or push a no-op commit if rerun unavailable.",
    ]

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
