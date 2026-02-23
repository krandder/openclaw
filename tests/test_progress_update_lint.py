import unittest

from scripts.progress_update_lint import lint_progress_update


class TestProgressUpdateLint(unittest.TestCase):
    def test_valid_message(self):
        msg = """Hypothesis:
We can prove the cron is delta-only by linting.

Action:
Added linter and tests.

Evidence:
- scripts/progress_update_lint.py exists
- tests/test_progress_update_lint.py exists

Conclusion:
Format can be mechanically checked.

Next:
Wire linter into reporter before send.
"""
        res = lint_progress_update(msg)
        self.assertTrue(res.ok, res.errors)

    def test_missing_heading(self):
        msg = """Hypothesis:
x

Action:
y

Evidence:
- something

Conclusion:
z
"""
        res = lint_progress_update(msg)
        self.assertFalse(res.ok)
        self.assertIn("missing_heading:Next:", res.errors)

    def test_empty_evidence(self):
        msg = """Hypothesis:
x

Action:
y

Evidence:

Conclusion:
z

Next:
n
"""
        res = lint_progress_update(msg)
        self.assertFalse(res.ok)
        self.assertIn("evidence_empty", res.errors)

    def test_blocker_count_2_requires_incident(self):
        msg = """Hypothesis:
We hit a recurring blocker.

Action:
No-op.

Evidence:
blocker_count=2

Conclusion:
Still blocked.

Next:
Wait.
"""
        res = lint_progress_update(msg)
        self.assertFalse(res.ok)
        self.assertIn("missing_incident_id_for_blocker_count_2", res.errors)

        ok_msg = msg.replace("blocker_count=2", "blocker_count=2 incident=2026-02-14-08")
        res2 = lint_progress_update(ok_msg)
        self.assertTrue(res2.ok, res2.errors)


if __name__ == "__main__":
    unittest.main()
