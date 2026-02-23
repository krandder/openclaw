import unittest

from scripts.announce_retry_normalize import normalize


class TestAnnounceRetryNormalize(unittest.TestCase):
    def test_disables_non_retryable_announce_job(self):
        src = {
            "jobs": [
                {
                    "id": "a1",
                    "enabled": True,
                    "delivery": {"mode": "announce", "channel": "telegram", "to": "-1"},
                    "state": {"consecutiveErrors": 2, "lastError": "chat not found"},
                }
            ]
        }
        out, changes = normalize(src)
        self.assertEqual(changes, ["a1:invalid_target"])
        self.assertFalse(out["jobs"][0]["enabled"])
        self.assertEqual(out["jobs"][0]["state"]["permanentFailure"]["metricKey"], "announce_permanent_failure.invalid_target")

    def test_keeps_transient_error_enabled(self):
        src = {
            "jobs": [
                {
                    "id": "a2",
                    "enabled": True,
                    "delivery": {"mode": "announce", "channel": "telegram", "to": "-1"},
                    "state": {"consecutiveErrors": 1, "lastError": "ETIMEDOUT upstream request timeout"},
                }
            ]
        }
        out, changes = normalize(src)
        self.assertEqual(changes, [])
        self.assertTrue(out["jobs"][0]["enabled"])


if __name__ == "__main__":
    unittest.main()
