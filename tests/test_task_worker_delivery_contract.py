import json
import unittest
from pathlib import Path

from scripts.cron_payload_lint import lint_job


JOBS_PATH = Path("/home/ubuntu/.openclaw/cron/jobs.json")
TASK_WORKER_ID = "a79546d4-b303-4bf5-938b-b972a6b2ebeb"


class TaskWorkerDeliveryContractTests(unittest.TestCase):
    def _task_worker_job(self):
        data = json.loads(JOBS_PATH.read_text(encoding="utf-8"))
        jobs = data.get("jobs", data)
        for job in jobs:
            if str(job.get("id")) == TASK_WORKER_ID:
                return job
        self.fail(f"task worker job not found: {TASK_WORKER_ID}")

    def test_task_worker_is_isolated_agentturn_with_silent_delivery(self):
        job = self._task_worker_job()
        self.assertEqual(job.get("sessionTarget"), "isolated")
        payload = job.get("payload") or {}
        self.assertEqual(payload.get("kind"), "agentTurn")

        delivery = job.get("delivery") or {}
        self.assertEqual(delivery.get("mode"), "none")
        for key in ("channel", "to", "threadId"):
            self.assertNotIn(key, delivery, f"delivery must not include {key} when mode=none")

    def test_task_worker_has_no_delivery_none_lint_failure(self):
        job = self._task_worker_job()
        findings = lint_job(job, models_status=None)
        fail_msgs = [f.message for f in findings if f.level == "FAIL"]
        self.assertFalse(
            any("delivery.mode=none forbids target fields" in m for m in fail_msgs),
            f"unexpected delivery none lint failure(s): {fail_msgs}",
        )


if __name__ == "__main__":
    unittest.main()
