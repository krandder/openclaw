import unittest

from scripts.announce_retry_policy import decide_announce_retry


class AnnounceRetryPolicyTests(unittest.TestCase):
    def test_non_retryable_error_marks_terminal_without_requeue(self):
        out = decide_announce_retry(
            "delivery.mode=none forbids target fields (channel,to,threadId)",
            attempt=1,
            max_attempts=5,
        )
        self.assertFalse(out["retry"])
        self.assertTrue(out["terminal"])
        self.assertEqual(out["reason"], "delivery_contract_violation")
        self.assertEqual(out["metricKey"], "announce_permanent_failure.delivery_contract_violation")

    def test_transient_error_retries_within_budget(self):
        out = decide_announce_retry("ETIMEDOUT upstream request timeout", attempt=1, max_attempts=3)
        self.assertTrue(out["retry"])
        self.assertFalse(out["terminal"])
        self.assertEqual(out["reason"], "transient_retry")
        self.assertEqual(out["metricKey"], "announce_retry.transient")

    def test_transient_error_stops_at_budget(self):
        out = decide_announce_retry("upstream 503", attempt=3, max_attempts=3)
        self.assertFalse(out["retry"])
        self.assertTrue(out["terminal"])
        self.assertEqual(out["reason"], "retry_budget_exhausted")
        self.assertEqual(out["metricKey"], "announce_permanent_failure.retry_budget_exhausted")


if __name__ == "__main__":
    unittest.main()
