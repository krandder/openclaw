#!/usr/bin/env python3
"""Progress update format linter.

Usage:
  python3 scripts/progress_update_lint.py --file /path/to/message.txt
  python3 scripts/progress_update_lint.py --text "..."

Exit codes:
  0 = OK
  2 = lint failed
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass

REQUIRED_HEADINGS = [
    "Hypothesis:",
    "Action:",
    "Evidence:",
    "Conclusion:",
    "Next:",
]


@dataclass
class LintResult:
    ok: bool
    errors: list[str]


def lint_progress_update(text: str) -> LintResult:
    errors: list[str] = []

    for h in REQUIRED_HEADINGS:
        if h not in text:
            errors.append(f"missing_heading:{h}")

    # 5-Whys integration gate:
    # If an update claims a recurring blocker threshold (blocker_count=2), it must reference
    # a 5WHY incident id so the problem is tracked systemically (not just repeated in updates).
    if re.search(r"\bblocker_count\s*=\s*2\b", text):
        if not re.search(r"\bincident\s*=\s*[0-9]{4}-[0-9]{2}-[0-9]{2}-[0-9]{2}\b", text, re.IGNORECASE):
            errors.append("missing_incident_id_for_blocker_count_2")

    # Evidence non-empty (at least one non-whitespace line after Evidence: before next heading/end)
    if "Evidence:" in text:
        # Evidence block = everything after the Evidence: heading until the next heading or end.
        start = text.find("Evidence:")
        after = text[start + len("Evidence:") :]

        # Find the earliest occurrence of any other heading at start-of-line.
        next_idx = None
        for h in ["Hypothesis:", "Action:", "Conclusion:", "Next:"]:
            m = re.search(rf"(?m)^\s*{re.escape(h)}", after)
            if m:
                i = m.start()
                next_idx = i if next_idx is None else min(next_idx, i)

        body = (after[:next_idx] if next_idx is not None else after).strip()
        if not body:
            errors.append("evidence_empty")

    # Discourage pure boilerplate
    if text.strip() in {"", "NO_REPLY"}:
        errors.append("message_empty_or_no_reply")

    return LintResult(ok=(len(errors) == 0), errors=errors)


def main() -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--file")
    g.add_argument("--text")
    args = ap.parse_args()

    if args.file:
        with open(args.file, "r", encoding="utf-8") as f:
            text = f.read()
    else:
        text = args.text

    res = lint_progress_update(text)
    if res.ok:
        print("OK")
        return 0

    for e in res.errors:
        print(f"ERR {e}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
