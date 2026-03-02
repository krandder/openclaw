#!/usr/bin/env python3
import json
import subprocess
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "recovery_guard.py"


def call(args):
    out = subprocess.check_output(["python3", str(SCRIPT), *args], text=True)
    return json.loads(out)


class RecoveryGuardTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.state = Path(self.tmpdir.name) / "state.json"

    def tearDown(self):
        self.tmpdir.cleanup()

    def _base(self, action="gateway-restart", **overrides):
        cfg = {
            "--action-class": action,
            "--state-file": str(self.state),
            "--cooldown-sec": "60",
            "--retry-budget": "6",
            "--open-sec": "120",
            "--failure-threshold": "2",
            "--failure-window-sec": "900",
            "--attempt-threshold": "3",
            "--attempt-window-sec": "1800",
            "--min-success-rate": "0.5",
            "--execution-affecting": "auto",
        }
        for k, v in overrides.items():
            cfg[k] = str(v)
        flat = []
        for k, v in cfg.items():
            flat.extend([k, v])
        return flat

    def test_threshold_driven_open_by_failures(self):
        base = self._base(**{"--cooldown-sec": 0})
        self.assertTrue(call(["decide", *base, "--now", "1000"])["allow"])
        r1 = call(["record", *base, "--result", "failure", "--now", "1001"])
        self.assertEqual(r1["stateAfter"], "CLOSED")

        self.assertTrue(call(["decide", *base, "--now", "1020"])["allow"])
        r2 = call(["record", *base, "--result", "failure", "--now", "1021"])
        self.assertEqual(r2["stateAfter"], "OPEN")

    def test_open_timeout_half_open_single_probe(self):
        base = self._base(**{"--cooldown-sec": 0})

        call(["decide", *base, "--now", "1000"])
        call(["record", *base, "--result", "failure", "--now", "1001"])
        call(["decide", *base, "--now", "1020"])
        call(["record", *base, "--result", "failure", "--now", "1021"])

        # still open before timeout
        blocked = call(["decide", *base, "--now", "1100"])
        self.assertFalse(blocked["allow"])
        self.assertEqual(blocked["reason"], "breaker_open")

        # half-open after timeout: one probe only
        probe = call(["decide", *base, "--now", "1142"])
        self.assertTrue(probe["allow"])
        self.assertEqual(probe["stateAfter"], "HALF_OPEN")

        blocked2 = call(["decide", *base, "--now", "1143"])
        self.assertFalse(blocked2["allow"])
        self.assertEqual(blocked2["reason"], "half_open_probe_consumed")

    def test_probe_success_closes_probe_failure_reopens(self):
        base = self._base(**{"--cooldown-sec": 0})

        # drive to open
        call(["decide", *base, "--now", "1000"])
        call(["record", *base, "--result", "failure", "--now", "1001"])
        call(["decide", *base, "--now", "1020"])
        call(["record", *base, "--result", "failure", "--now", "1021"])

        # half-open success -> closed
        call(["decide", *base, "--now", "1142"])
        succ = call(["record", *base, "--result", "success", "--now", "1143"])
        self.assertEqual(succ["stateAfter"], "CLOSED")

        # open again and fail half-open probe
        call(["decide", *base, "--now", "1200"])
        call(["record", *base, "--result", "failure", "--now", "1201"])
        call(["decide", *base, "--now", "1220"])
        call(["record", *base, "--result", "failure", "--now", "1221"])
        call(["decide", *base, "--now", "1342"])
        fail = call(["record", *base, "--result", "failure", "--now", "1343"])
        self.assertEqual(fail["stateAfter"], "OPEN")

    def test_safe_mode_blocks_execution_affecting_when_closed(self):
        base = self._base(action="gateway-restart", **{"--cooldown-sec": 0})

        call(["set-safe-mode", "--state-file", str(self.state), "--active", "true", "--reason", "incident", "--now", "1000"])
        out = call(["decide", *base, "--now", "1001"])
        self.assertFalse(out["allow"])
        self.assertEqual(out["reason"], "safe_mode_active")
        self.assertTrue(out["safeModeActive"])

    def test_safe_mode_allows_non_execution_affecting(self):
        base = self._base(action="exporter-restart", **{"--cooldown-sec": 0})

        call(["set-safe-mode", "--state-file", str(self.state), "--active", "true", "--reason", "incident", "--now", "1000"])
        out = call(["decide", *base, "--now", "1001"])
        self.assertTrue(out["allow"])

    def test_per_action_class_state_is_isolated(self):
        gateway = self._base(action="gateway-restart", **{"--cooldown-sec": 0})
        executor = self._base(action="executor-restart", **{"--cooldown-sec": 0})

        # Open gateway class breaker.
        call(["decide", *gateway, "--now", "1000"])
        call(["record", *gateway, "--result", "failure", "--now", "1001"])
        call(["decide", *gateway, "--now", "1020"])
        call(["record", *gateway, "--result", "failure", "--now", "1021"])

        gateway_status = call(["status", *gateway, "--now", "1022"])
        executor_status = call(["status", *executor, "--now", "1022"])

        self.assertEqual(gateway_status["state"], "OPEN")
        self.assertEqual(executor_status["state"], "CLOSED")

        # Executor class remains independently runnable.
        self.assertTrue(call(["decide", *executor, "--now", "1023"])["allow"])

    def test_configurable_threshold_fixture(self):
        base = self._base(
            action="gateway-restart",
            **{
                "--cooldown-sec": 0,
                "--failure-threshold": 3,
                "--failure-window-sec": 600,
                "--attempt-threshold": 4,
                "--attempt-window-sec": 600,
                "--min-success-rate": 0.75,
            },
        )

        call(["decide", *base, "--now", "1000"])
        r1 = call(["record", *base, "--result", "failure", "--now", "1001"])
        self.assertEqual(r1["stateAfter"], "CLOSED")

        call(["decide", *base, "--now", "1020"])
        r2 = call(["record", *base, "--result", "failure", "--now", "1021"])
        self.assertEqual(r2["stateAfter"], "CLOSED")

        call(["decide", *base, "--now", "1040"])
        r3 = call(["record", *base, "--result", "failure", "--now", "1041"])
        self.assertEqual(r3["stateAfter"], "OPEN")

    def test_configurable_attempt_success_rate_threshold_fixture(self):
        base = self._base(
            action="gateway-restart",
            **{
                "--cooldown-sec": 0,
                "--failure-threshold": 99,
                "--failure-window-sec": 600,
                "--attempt-threshold": 3,
                "--attempt-window-sec": 300,
                "--min-success-rate": 0.7,
            },
        )

        call(["decide", *base, "--now", "1000"])
        self.assertEqual(call(["record", *base, "--result", "success", "--now", "1001"])["stateAfter"], "CLOSED")

        call(["decide", *base, "--now", "1010"])
        self.assertEqual(call(["record", *base, "--result", "failure", "--now", "1011"])["stateAfter"], "CLOSED")

        call(["decide", *base, "--now", "1020"])
        out = call(["record", *base, "--result", "failure", "--now", "1021"])
        self.assertEqual(out["stateAfter"], "OPEN")
        self.assertEqual(out["attemptsWindow"], 3)
        self.assertLess(out["successRateWindow"], 0.7)


if __name__ == "__main__":
    unittest.main()
