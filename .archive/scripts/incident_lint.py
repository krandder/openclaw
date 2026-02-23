#!/usr/bin/env python3
"""incident_lint.py

Lints 5WHY.md incident entries against a minimum quality bar.

Checks (per incident):
- Problem statement section present
- Evidence section present
- 5 Whys section present with depth >= 4
- Corrective actions include Prevention/Detection/Recovery
- Owner and deadline present
- Verification metrics present

Usage:
  python3 scripts/incident_lint.py [path/to/5WHY.md]

Exit codes:
  0: OK
  2: lint failures
  3: file read/parse error
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path


INCIDENT_RE = re.compile(r"^## Incident (?P<id>\d{4}-\d{2}-\d{2}-\d{2}):(?P<title>.*)$", re.M)


@dataclass
class IncidentLintResult:
    incident_id: str
    ok: bool
    errors: list[str]


def _slice_incidents(md: str) -> list[tuple[str, str]]:
    """Return list of (incident_id, incident_markdown)"""
    matches = list(INCIDENT_RE.finditer(md))
    out: list[tuple[str, str]] = []
    for i, m in enumerate(matches):
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(md)
        inc_md = md[start:end]
        out.append((m.group("id"), inc_md))
    return out


def lint_incident(incident_id: str, inc_md: str) -> IncidentLintResult:
    errors: list[str] = []

    def has_heading(name: str) -> bool:
        # Accept both '##' and '###' style headings.
        pattern = re.compile(rf"^###?\s+{re.escape(name)}\s*$", re.M)
        return bool(pattern.search(inc_md))

    def has_label(name: str) -> bool:
        # Legacy incidents often use label-style sections like `Problem statement:`.
        pattern = re.compile(rf"^\s*{re.escape(name)}\s*:\s*$", re.M)
        return bool(pattern.search(inc_md))

    def has_section(name: str) -> bool:
        return has_heading(name) or has_label(name)

    # Required headings
    for h in [
        "Problem statement",
        "Evidence",
        "5 Whys",
        "Corrective actions",
        "Owner and deadline",
        "Verification",  # some older entries use 'Verification'
    ]:
        if not has_section(h):
            # Allow 'Verification metrics' as alternative to 'Verification'
            if h == "Verification" and has_section("Verification metrics"):
                continue
            errors.append(f"missing_section:{h}")

    # 5 Whys depth
    whys = re.findall(r"^\s*\d+\.\s*Why\b", inc_md, flags=re.M)
    if len(whys) < 4:
        errors.append(f"why_depth_lt_4:{len(whys)}")

    # Corrective actions subheadings
    for h in ["Prevention", "Detection", "Recovery"]:
        if not (has_heading(h) or has_label(h)):
            errors.append(f"missing_control:{h}")

    # Owner and deadline content checks (lightweight)
    owner_line = re.search(r"^\s*-\s*Owner:\s*\S.+$", inc_md, flags=re.M)
    deadline_line = re.search(r"^\s*-\s*Deadline:\s*\S.+$", inc_md, flags=re.M)
    if not owner_line:
        errors.append("missing_owner_line")
    if not deadline_line:
        errors.append("missing_deadline_line")

    # Evidence should not be placeholder-only
    evidence_block = None
    m = re.search(r"(^###?\s+Evidence\s*$|^\s*Evidence\s*:\s*$)", inc_md, flags=re.M)
    if m:
        # naive: evidence section is until next heading at same or higher level
        rest = inc_md[m.end() :]
        m2 = re.search(r"^###?\s+", rest, flags=re.M)
        evidence_block = rest[: m2.start()] if m2 else rest
        bullets = [ln.strip() for ln in evidence_block.splitlines() if ln.strip().startswith("-")]
        if len(bullets) == 0:
            errors.append("evidence_empty")

    ok = len(errors) == 0
    return IncidentLintResult(incident_id=incident_id, ok=ok, errors=errors)


def lint_file(path: Path) -> tuple[bool, list[IncidentLintResult]]:
    md = path.read_text(encoding="utf-8")
    incidents = _slice_incidents(md)
    results = [lint_incident(inc_id, inc_md) for inc_id, inc_md in incidents]
    ok = all(r.ok for r in results) if results else True
    return ok, results


def main(argv: list[str]) -> int:
    path = Path(argv[1]) if len(argv) > 1 else Path("5WHY.md")
    try:
        ok, results = lint_file(path)
    except Exception as e:
        print(f"ERROR: failed to lint {path}: {e}")
        return 3

    failures = [r for r in results if not r.ok]
    if not failures:
        print(f"OK: {path} incidents={len(results)}")
        return 0

    print(f"FAIL: {path} incidents={len(results)} failures={len(failures)}")
    for r in failures:
        print(f"- Incident {r.incident_id}: " + ",".join(r.errors))
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
