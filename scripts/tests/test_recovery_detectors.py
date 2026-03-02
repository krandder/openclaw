#!/usr/bin/env python3
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import recovery_detectors as rd  # noqa: E402


class RecoveryDetectorPrimitiveTests(unittest.TestCase):
    def test_taxonomy_covers_section2_detector_set(self):
        expected = {
            "gateway.down",
            "executor.stall",
            "session.stale_lane",
            "cron.miss",
            "ingestion.lag",
            "dashboard.exporter_stale",
        }
        self.assertEqual(set(rd.RECOVERABLE_INCIDENT_TAXONOMY.keys()), expected)

    def test_consecutive_failure_gate_triggers_only_after_threshold(self):
        gate = rd.ConsecutiveFailureGate("gateway.down", required_failures=2)
        d1 = gate.observe(success=False)
        self.assertFalse(d1.fired)
        self.assertEqual(d1.breach_count, 1)

        d2 = gate.observe(success=False)
        self.assertTrue(d2.fired)
        self.assertEqual(d2.breach_count, 2)

    def test_consecutive_failure_gate_resets_on_success(self):
        gate = rd.ConsecutiveFailureGate("executor.stall", required_failures=2)
        gate.observe(success=False)
        gate.observe(success=True)
        self.assertEqual(gate.consecutive_failures, 0)

        d3 = gate.observe(success=False)
        self.assertFalse(d3.fired)
        d4 = gate.observe(success=False)
        self.assertTrue(d4.fired)

    def test_threshold_gate_requires_consecutive_breaches(self):
        gate = rd.ThresholdGate(
            "ingestion.lag",
            threshold=10,
            comparator=">",
            required_consecutive_breaches=2,
        )

        self.assertFalse(gate.observe(9).fired)
        self.assertFalse(gate.observe(11).fired)
        # equal value is not a breach for ">" and resets sequence
        self.assertFalse(gate.observe(10).fired)
        self.assertFalse(gate.observe(12).fired)
        self.assertTrue(gate.observe(13).fired)

    def test_threshold_gate_comparator_ge(self):
        gate = rd.ThresholdGate(
            "cron.miss",
            threshold=2.0,
            comparator=">=",
            required_consecutive_breaches=1,
        )
        self.assertTrue(gate.observe(2.0).fired)

    def test_default_detector_builder_shapes(self):
        detectors = rd.build_section2_detectors()
        self.assertEqual(len(detectors), 6)

        # gateway requires consecutive failures
        g = detectors["gateway.down"]
        self.assertIsInstance(g, rd.ConsecutiveFailureGate)
        self.assertEqual(g.required_failures, 2)

        # ingestion lag requires sustained threshold breach (2 checks)
        lag = detectors["ingestion.lag"]
        self.assertIsInstance(lag, rd.ThresholdGate)
        self.assertEqual(lag.required_consecutive_breaches, 2)


if __name__ == "__main__":
    unittest.main()
