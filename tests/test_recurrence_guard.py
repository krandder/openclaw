import json
import os
import tempfile
import unittest
from pathlib import Path


class TestRecurrenceGuard(unittest.TestCase):
    def test_trigger_on_consecutive_repeat(self):
        # Run the script twice with same signature and ensure it triggers on 2nd.
        import subprocess, sys

        ws = Path(__file__).resolve().parents[1]
        script = ws / "scripts" / "recurrence_guard.py"

        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            state_path = td / "state.json"
            why_path = td / "5WHY.md"
            why_path.write_text("# 5WHY\n\n", encoding="utf-8")

            env = os.environ.copy()
            env["OPENCLAW_RECURRENCE_STATE_PATH"] = str(state_path)
            env["OPENCLAW_5WHY_PATH"] = str(why_path)

            cmd = [sys.executable, str(script), "--component", "test:comp", "--signature", "sigA"]
            out1 = subprocess.check_output(cmd, cwd=str(ws), text=True, env=env).strip()
            out2 = subprocess.check_output(cmd, cwd=str(ws), text=True, env=env).strip()
            self.assertEqual(out1, "NO_TRIGGER")
            self.assertTrue(out2.startswith("TRIGGER incident="))
            # Verify incident appended
            md = why_path.read_text(encoding="utf-8")
            self.assertIn("## Incident", md)
            self.assertIn("sigA", md)


if __name__ == "__main__":
    unittest.main()
