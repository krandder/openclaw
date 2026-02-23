import unittest

from scripts.cron_delivery_normalize import normalize


class CronDeliveryNormalizeTests(unittest.TestCase):
    def test_strips_targets_when_mode_none(self):
        data = {
            "jobs": [
                {
                    "id": "a",
                    "name": "silent",
                    "delivery": {
                        "mode": "none",
                        "channel": "telegram",
                        "to": "-123",
                        "threadId": "9",
                    },
                }
            ]
        }
        out, changes = normalize(data)
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]["removed"], ["channel", "to", "threadId"])
        self.assertEqual(out["jobs"][0]["delivery"], {"mode": "none"})

    def test_keeps_targets_for_announce(self):
        data = {
            "jobs": [
                {
                    "id": "b",
                    "delivery": {"mode": "announce", "channel": "telegram", "to": "-1"},
                }
            ]
        }
        out, changes = normalize(data)
        self.assertEqual(changes, [])
        self.assertEqual(out["jobs"][0]["delivery"]["channel"], "telegram")


if __name__ == "__main__":
    unittest.main()
