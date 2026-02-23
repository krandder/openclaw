import os
import tempfile
import unittest

from scripts.rate_limit import check_and_increment


class TestRateLimit(unittest.TestCase):
    def test_fixed_window_allows_then_denies(self):
        with tempfile.TemporaryDirectory() as td:
            state = os.path.join(td, "state.json")
            key = "telegram:kas:progress"

            # bucket fixed by now=0..9 with per_seconds=10
            for i in range(3):
                d = check_and_increment(state_path=state, key=key, max_events=3, per_seconds=10, now=1.0)
                self.assertTrue(d.allowed)

            d4 = check_and_increment(state_path=state, key=key, max_events=3, per_seconds=10, now=1.0)
            self.assertFalse(d4.allowed)

    def test_new_bucket_resets_count(self):
        with tempfile.TemporaryDirectory() as td:
            state = os.path.join(td, "state.json")
            key = "k"

            d1 = check_and_increment(state_path=state, key=key, max_events=1, per_seconds=10, now=1.0)
            self.assertTrue(d1.allowed)
            d2 = check_and_increment(state_path=state, key=key, max_events=1, per_seconds=10, now=1.0)
            self.assertFalse(d2.allowed)

            # next bucket
            d3 = check_and_increment(state_path=state, key=key, max_events=1, per_seconds=10, now=11.0)
            self.assertTrue(d3.allowed)


if __name__ == "__main__":
    unittest.main()
