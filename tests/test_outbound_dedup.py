import os
import tempfile
import unittest

# Ensure we can import from workspace/scripts
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "scripts")))

import outbound_dedup  # type: ignore


class TestOutboundDedup(unittest.TestCase):
    def test_dedup_same_delta_within_window(self):
        with tempfile.TemporaryDirectory() as td:
            state_path = os.path.join(td, "dedup.json")
            d1 = outbound_dedup.decide(
                job_id="jobA",
                text="msg with timestamp 2026-01-01T00:00:00Z",
                window_seconds=3600,
                state_path=state_path,
                delta="semantic:task=T33 status=in-progress",
            )
            self.assertTrue(d1.should_send)

            d2 = outbound_dedup.decide(
                job_id="jobA",
                text="msg with timestamp 2026-01-01T00:00:01Z",
                window_seconds=3600,
                state_path=state_path,
                delta="semantic:task=T33 status=in-progress",
            )
            self.assertFalse(d2.should_send)
            self.assertIn("duplicate_within_window", d2.reason)

    def test_no_dedup_when_delta_changes(self):
        with tempfile.TemporaryDirectory() as td:
            state_path = os.path.join(td, "dedup.json")
            d1 = outbound_dedup.decide(
                job_id="jobA",
                text="whatever",
                window_seconds=3600,
                state_path=state_path,
                delta="delta=v1",
            )
            self.assertTrue(d1.should_send)

            d2 = outbound_dedup.decide(
                job_id="jobA",
                text="whatever",
                window_seconds=3600,
                state_path=state_path,
                delta="delta=v2",
            )
            self.assertTrue(d2.should_send)


if __name__ == "__main__":
    unittest.main()
