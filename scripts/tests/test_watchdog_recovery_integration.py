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

    def _write_fake(self, base: pathlib.Path, name: str, content: str) -> None:
        p = base / name
        p.write_text(content, encoding="utf-8")
        p.chmod(0o755)

    def _run_watchdog_with_simulated_audit_failure(self, extra_env: dict[str, str]) -> tuple[subprocess.CompletedProcess[str], pathlib.Path, pathlib.Path]:
        td = tempfile.TemporaryDirectory(prefix="t636_watchdog_")
        self.addCleanup(td.cleanup)
        ws = pathlib.Path(td.name)

        (ws / "scripts").mkdir(parents=True, exist_ok=True)
        (ws / "logs").mkdir(parents=True, exist_ok=True)
        (ws / "team").mkdir(parents=True, exist_ok=True)
        (ws / "data" / "recovery").mkdir(parents=True, exist_ok=True)
        (ws / "data" / "incidents").mkdir(parents=True, exist_ok=True)
        (ws / ".taskmaster" / "tasks").mkdir(parents=True, exist_ok=True)

        (ws / "team" / "TASK_LOG.md").write_text("", encoding="utf-8")
        (ws / ".taskmaster" / "tasks" / "tasks.json").write_text('{"master":{"tasks":[]}}', encoding="utf-8")

        for name in ["recovery_guard.py", "recovery_audit_sink.py", "task_log_append.py", "incident.py"]:
            (ws / "scripts" / name).symlink_to(WORKSPACE / "scripts" / name)

        fake_bin = ws / "fake-bin"
        fake_bin.mkdir(parents=True, exist_ok=True)
        calls = ws / "calls.log"

        self._write_fake(
            fake_bin,
            "curl",
            """#!/usr/bin/env bash
if [[ "${OPENCLAW_FAKE_GATEWAY_HEALTHY:-0}" == "1" ]]; then
  exit 0
fi
exit 1
""",
        )
        self._write_fake(
            fake_bin,
            "systemctl",
            """#!/usr/bin/env bash
set -euo pipefail
echo "systemctl $*" >> "${CALLS_LOG}"
if [[ "${1:-}" == "--user" && "${2:-}" == "is-active" ]]; then
  echo "inactive"
  exit 0
fi
exit 0
""",
        )
        self._write_fake(
            fake_bin,
            "openclaw",
            """#!/usr/bin/env bash
set -euo pipefail
if [[ "${1:-}" == "devices" && "${2:-}" == "list" ]]; then
  if [[ "${OPENCLAW_FAKE_PENDING_REPAIR:-0}" == "1" ]]; then
    echo '{"pending":[{"requestId":"req-repair-1","flags":["repair"]}]}'
  else
    echo '{"pending":[]}'
  fi
  exit 0
fi
if [[ "${1:-}" == "devices" && "${2:-}" == "approve" ]]; then
  echo "openclaw devices approve ${3:-}" >> "${CALLS_LOG}"
  exit 0
fi
exit 0
""",
        )

        env = os.environ.copy()
        env["OPENCLAW_STATE_DIR"] = str(ws)
        env["OPENCLAW_DISABLE_INCIDENT_TELEGRAM"] = "1"
        env["CALLS_LOG"] = str(calls)
        env["PATH"] = f"{fake_bin}:{env['PATH']}"
        env.update(extra_env)

        cp = subprocess.run(["bash", str(WATCHDOG)], text=True, capture_output=True, env=env)
        return cp, ws, calls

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

    def test_watchdog_fail_closed_when_task_log_sink_fails(self) -> None:
        cp, ws, calls = self._run_watchdog_with_simulated_audit_failure(
            {"RECOVERY_AUDIT_SIMULATE_TASK_LOG_FAIL": "1"}
        )
        self.assertEqual(cp.returncode, 0, cp.stderr)

        log_text = (ws / "logs" / "watchdog.log").read_text(encoding="utf-8")
        self.assertIn("FAIL-CLOSED recovery_audit", log_text)
        self.assertIn("Skipping gateway restart due to recovery audit failure", log_text)

        calls_text = calls.read_text(encoding="utf-8") if calls.exists() else ""
        self.assertNotIn("restart openclaw-gateway.service", calls_text)

    def test_watchdog_fail_closed_when_incident_sink_fails(self) -> None:
        cp, ws, calls = self._run_watchdog_with_simulated_audit_failure(
            {"RECOVERY_AUDIT_SIMULATE_INCIDENT_FAIL": "1"}
        )
        self.assertEqual(cp.returncode, 0, cp.stderr)

        log_text = (ws / "logs" / "watchdog.log").read_text(encoding="utf-8")
        self.assertIn("FAIL-CLOSED recovery_audit", log_text)
        self.assertIn("Skipping gateway restart due to recovery audit failure", log_text)

        calls_text = calls.read_text(encoding="utf-8") if calls.exists() else ""
        self.assertNotIn("restart openclaw-gateway.service", calls_text)

        fallback = ws / "data" / "recovery" / "audit-failures.jsonl"
        self.assertTrue(fallback.exists())
        row = json.loads(fallback.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(row["sink"], "incident")

    def test_watchdog_pairing_repair_fail_closed_when_audit_fails(self) -> None:
        cp, ws, calls = self._run_watchdog_with_simulated_audit_failure(
            {
                "OPENCLAW_FAKE_GATEWAY_HEALTHY": "1",
                "OPENCLAW_FAKE_PENDING_REPAIR": "1",
                "RECOVERY_AUDIT_SIMULATE_TASK_LOG_FAIL": "1",
            }
        )
        self.assertEqual(cp.returncode, 0, cp.stderr)

        log_text = (ws / "logs" / "watchdog.log").read_text(encoding="utf-8")
        self.assertIn("Skipping repair auto-approval due to recovery audit failure", log_text)

        calls_text = calls.read_text(encoding="utf-8") if calls.exists() else ""
        self.assertNotIn("openclaw devices approve", calls_text)

    def test_watchdog_failure_audit_failure_logs_fail_closed_diagnostics(self) -> None:
        cp, ws, calls = self._run_watchdog_with_simulated_audit_failure(
            {"RECOVERY_AUDIT_SIMULATE_INCIDENT_FAIL_PHASE": "failure"}
        )
        self.assertEqual(cp.returncode, 0, cp.stderr)

        log_text = (ws / "logs" / "watchdog.log").read_text(encoding="utf-8")
        self.assertIn("Recovery failure outcome could not be audited (gateway-restart failure)", log_text)

        calls_text = calls.read_text(encoding="utf-8") if calls.exists() else ""
        self.assertIn("restart openclaw-gateway.service", calls_text)

        fallback = ws / "data" / "recovery" / "audit-failures.jsonl"
        self.assertTrue(fallback.exists())
        row = json.loads(fallback.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(row["sink"], "incident")
        self.assertEqual(row["phase"], "failure")


if __name__ == "__main__":
    unittest.main()
