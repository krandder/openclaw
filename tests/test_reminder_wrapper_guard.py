import subprocess
import sys
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "reminder_wrapper_guard.py"


def run(inp: str) -> str:
    p = subprocess.run(
        [sys.executable, str(SCRIPT)],
        input=inp,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    )
    return p.stdout.strip("\n")


class ReminderWrapperGuardTests(unittest.TestCase):
    def test_empty_is_no_reply(self):
        self.assertEqual(run("\n"), "NO_REPLY")

    def test_wrapper_is_no_reply(self):
        self.assertEqual(run("scheduled reminder has been triggered"), "NO_REPLY")
        self.assertEqual(run("  Reminder Triggered.  "), "NO_REPLY")

    def test_non_wrapper_passes_through(self):
        msg = "Hypothesis: X\nAction: Y\nEvidence: Z"
        self.assertEqual(run(msg), msg)


if __name__ == "__main__":
    unittest.main()
