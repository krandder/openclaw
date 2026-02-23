import unittest
from unittest.mock import patch

from scripts.cron_slo_report import Run, parse_run, summarize


class CronSloReportTests(unittest.TestCase):
    def test_parse_run_accepts_core_fields(self):
        run = parse_run(
            {
                "jobId": "job-a",
                "status": "error",
                "durationMs": 1234,
                "startedAtMs": 1_700_000_000_000,
                "error": "boom",
            }
        )
        self.assertIsNotNone(run)
        self.assertEqual(run.job_id, "job-a")
        self.assertEqual(run.status, "error")
        self.assertEqual(run.duration_ms, 1234.0)
        self.assertEqual(run.started_ms, 1_700_000_000_000)
        self.assertEqual(run.error, "boom")

    def test_summarize_computes_error_rate_and_percentiles(self):
        now_ms = 1_700_000_300_000
        runs = [
            Run("job-a", "ok", 1000.0, now_ms - 10_000, ""),
            Run("job-a", "ok", 2000.0, now_ms - 20_000, ""),
            Run("job-a", "error", 3000.0, now_ms - 30_000, "boom"),
            Run("job-a", "ok", 4000.0, now_ms - 40_000, ""),
            Run("job-a", "ok", 5000.0, now_ms - 50_000, ""),
        ]
        with patch("scripts.cron_slo_report.time.time", return_value=now_ms / 1000):
            summary = summarize(runs, window_minutes=60)

        self.assertIn("job-a", summary)
        s = summary["job-a"]
        self.assertEqual(s["runs"], 5)
        self.assertEqual(s["errors"], 1)
        self.assertAlmostEqual(s["errorRate"], 0.2)
        self.assertEqual(s["p50Ms"], 3000.0)
        self.assertEqual(s["p95Ms"], 4800.0)
        self.assertEqual(s["lastError"], "boom")


if __name__ == "__main__":
    unittest.main()
