import json
import subprocess
import tempfile
import time
import unittest
from pathlib import Path


class CronSloReportAlertDedupeTests(unittest.TestCase):
    def test_duplicate_breach_is_suppressed_within_cooldown(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            runs_dir = tmp / "runs"
            runs_dir.mkdir(parents=True, exist_ok=True)
            state_path = tmp / "state.json"

            now_ms = int(time.time() * 1000)
            run_obj = {
                "jobId": "task-worker",
                "status": "error",
                "durationMs": 25000,
                "startedAtMs": now_ms,
                "error": "synthetic failure",
            }
            (runs_dir / "task-worker.jsonl").write_text(json.dumps(run_obj) + "\n", encoding="utf-8")

            script = Path("/home/ubuntu/.openclaw/workspace/scripts/cron_slo_report.py")
            base_cmd = [
                "python3",
                str(script),
                "--runs-dir",
                str(runs_dir),
                "--state-path",
                str(state_path),
                "--window-minutes",
                "60",
                "--min-runs",
                "1",
                "--error-rate-threshold",
                "0.2",
                "--p95-ms-threshold",
                "15000",
                "--alert-cooldown-seconds",
                "3600",
            ]

            first = subprocess.run(base_cmd, check=True, capture_output=True, text=True)
            self.assertIn("CRON_SLO_ALERT", first.stdout)

            second = subprocess.run(base_cmd, check=True, capture_output=True, text=True)
            self.assertEqual("NO_REPLY", second.stdout.strip())


if __name__ == "__main__":
    unittest.main()
