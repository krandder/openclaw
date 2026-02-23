import unittest

from scripts.cron_payload_lint import lint_job


class CronPayloadLintDeliveryNoneTests(unittest.TestCase):
    def test_delivery_none_with_targets_fails(self):
        job = {
            "id": "job-1",
            "name": "silent job",
            "enabled": True,
            "payload": {"kind": "systemEvent", "text": "noop"},
            "delivery": {
                "mode": "none",
                "channel": "telegram",
                "to": "123",
            },
        }

        findings = lint_job(job, models_status=None)
        fail_msgs = [f.message for f in findings if f.level == "FAIL"]
        self.assertTrue(any("delivery.mode=none forbids target fields" in m for m in fail_msgs))


if __name__ == "__main__":
    unittest.main()
