#!/usr/bin/env python3
"""Integration checks for guarded recovery wiring (T618)."""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve()
WORKSPACE = None
for base in (HERE.parents[1], HERE.parents[2]):
    if (base / "scripts" / "watchdog.sh").is_file() and (base / "scripts" / "recovery_guard.py").is_file():
        WORKSPACE = base
        break
if WORKSPACE is None:
    WORKSPACE = HERE.parents[1]
WATCHDOG = WORKSPACE / "scripts" / "watchdog.sh"
GUARD = WORKSPACE / "scripts" / "recovery_guard.py"


class WatchdogRecoveryIntegrationTests(unittest.TestCase):
    def _guard_base(self, state_file: str) -> list[str]:
        return [
            "--action-class",
            "gateway-restart",
            "--state-file",
            state_file,
            "--cooldown-sec",
            "0",
            "--retry-budget",
            "6",
            "--open-sec",
            "120",
            "--failure-threshold",
            "2",
            "--failure-window-sec",
            "900",
            "--attempt-threshold",
            "3",
            "--attempt-window-sec",
            "1800",
            "--min-success-rate",
            "0.5",
            "--execution-affecting",
            "auto",
        ]

    def test_watchdog_contains_guard_and_audit_markers(self) -> None:
        text = WATCHDOG.read_text(encoding="utf-8")
        required_markers = [
            "recovery_guard.py",
            "recovery_guard_decide",
            "recovery_guard_record",
            "watchdog-actions.jsonl",
            "gateway-restart",
            "executor-restart",
            "exporter-restart",
            "recovery_audit",
        ]
        missing = [m for m in required_markers if m not in text]
        self.assertFalse(missing, f"Missing watchdog integration markers: {missing}")

    def test_watchdog_avoids_set_e_post_increment_traps(self) -> None:
        text = WATCHDOG.read_text(encoding="utf-8")
        unsafe_patterns = ["((issues++))", "((fixes++))", "((++issues))", "((++fixes))"]
        present = [p for p in unsafe_patterns if p in text]
        self.assertFalse(present, f"Unsafe arithmetic patterns present: {present}")

    def test_guard_allow_reject_recover_sequence(self) -> None:
        with tempfile.TemporaryDirectory(prefix="t618_guard_") as td:
            state = os.path.join(td, "state.json")
            base = self._guard_base(state)

            decide_1 = subprocess.check_output(
                ["python3", str(GUARD), "decide", *base, "--now", "1000"],
                text=True,
            )
            d1 = json.loads(decide_1)
            self.assertTrue(d1.get("allow"), f"Unexpected first decision: {d1}")

            subprocess.check_call(
                ["python3", str(GUARD), "record", *base, "--result", "failure", "--now", "1001"]
            )
            subprocess.check_call(
                ["python3", str(GUARD), "record", *base, "--result", "failure", "--now", "1021"]
            )

            decide_2 = subprocess.check_output(
                ["python3", str(GUARD), "decide", *base, "--now", "1030"],
                text=True,
            )
            d2 = json.loads(decide_2)
            self.assertFalse(d2.get("allow"), f"Breaker did not block: {d2}")

            subprocess.check_call(["python3", str(GUARD), "reset", *base])
            decide_3 = subprocess.check_output(
                ["python3", str(GUARD), "decide", *base, "--now", "1100"],
                text=True,
            )
            d3 = json.loads(decide_3)
            self.assertTrue(d3.get("allow"), f"Post-reset decision not allowed: {d3}")


if __name__ == "__main__":
    unittest.main()
