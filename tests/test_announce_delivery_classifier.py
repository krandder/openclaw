import unittest

from scripts.announce_delivery_classifier import classify_announce_error, should_retry_announce_error


class AnnounceDeliveryClassifierTests(unittest.TestCase):
    def test_missing_target_is_non_retryable(self):
        out = classify_announce_error("Bad config: missing chatId target for announce delivery")
        self.assertFalse(out["retryable"])
        self.assertEqual(out["reason"], "missing_target")

    def test_invalid_chat_is_non_retryable(self):
        out = classify_announce_error({"message": "Telegram API error: chat not found"})
        self.assertFalse(out["retryable"])
        self.assertEqual(out["reason"], "invalid_target")

    def test_delivery_contract_violation_is_non_retryable(self):
        out = classify_announce_error(
            "delivery.mode=none forbids target fields (channel,to,threadId); remove them"
        )
        self.assertFalse(out["retryable"])
        self.assertEqual(out["reason"], "delivery_contract_violation")

    def test_network_error_is_retryable(self):
        out = classify_announce_error("ETIMEDOUT upstream request timeout")
        self.assertTrue(out["retryable"])
        self.assertEqual(out["reason"], "transient_or_unknown")

    def test_helper_should_retry(self):
        self.assertFalse(should_retry_announce_error("peer_id_invalid"))
        self.assertTrue(should_retry_announce_error("temporary upstream 503"))


if __name__ == "__main__":
    unittest.main()
