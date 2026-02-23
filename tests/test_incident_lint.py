import unittest

from pathlib import Path

# Allow running tests from repo root
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.incident_lint import lint_incident


GOOD = """
## Incident 2026-02-14-99: Example

## Problem statement
- One concrete problem with window.

## Evidence
- Log line 2026-02-14 00:00 UTC

## 5 Whys
1. Why?
- A
2. Why?
- B
3. Why?
- C
4. Why?
- D

## Corrective actions
### Prevention
- P
### Detection
- D
### Recovery
- R

## Owner and deadline
- Owner: test
- Deadline: 2026-02-15

## Verification metrics
- Metric A: ok
"""

BAD = """
## Incident 2026-02-14-98: Bad

## Problem statement
- missing evidence and controls

## 5 Whys
1. Why?
- only one

## Owner and deadline
- Owner: test
"""


class TestIncidentLint(unittest.TestCase):
    def test_good_incident_ok(self):
        r = lint_incident("2026-02-14-99", GOOD)
        self.assertTrue(r.ok)

    def test_bad_incident_fails(self):
        r = lint_incident("2026-02-14-98", BAD)
        self.assertFalse(r.ok)
        self.assertIn("missing_section:Evidence", r.errors)
        self.assertIn("why_depth_lt_4:1", r.errors)
        self.assertIn("missing_control:Prevention", r.errors)
        self.assertIn("missing_deadline_line", r.errors)


if __name__ == "__main__":
    unittest.main()
