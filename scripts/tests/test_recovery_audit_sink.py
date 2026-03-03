#!/usr/bin/env python3
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "recovery_audit_sink.py"


class RecoveryAuditSinkTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = Path(self.tmp.name)
        (self.ws / "scripts").mkdir(parents=True, exist_ok=True)
        (self.ws / "data" / "recovery").mkdir(parents=True, exist_ok=True)

        # Reuse real helper scripts via symlink so python3 <script> works unchanged.
        real_append = Path("/home/ubuntu/.openclaw/workspace/scripts/task_log_append.py")
        real_incident = Path("/home/ubuntu/.openclaw/workspace/scripts/incident.py")

        os.symlink(real_append, self.ws / "scripts" / "task_log_append.py")
        os.symlink(real_incident, self.ws / "scripts" / "incident.py")

        (self.ws / "team").mkdir(parents=True, exist_ok=True)
        (self.ws / "team" / "TASK_LOG.md").write_text("", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def run_sink(self, extra_env=None, phase: str = "attempt"):
        env = os.environ.copy()
        env["OPENCLAW_STATE_DIR"] = str(self.ws)
        env["OPENCLAW_DISABLE_INCIDENT_TELEGRAM"] = "1"
        if extra_env:
            env.update(extra_env)
        cp = subprocess.run(
            [
                "python3",
                str(SCRIPT),
                "--task-id",
                "636",
                "--action-class",
                "gateway-restart",
                "--detector",
                "gateway-health",
                "--phase",
                phase,
                "--severity",
                "warning",
                "--summary",
                "gateway auto-restart attempt",
                "--detail",
                "guard_reason=allowed",
            ],
            text=True,
            capture_output=True,
            env=env,
        )
        return cp

    def test_success_writes_both_sinks(self):
        cp = self.run_sink()
        self.assertEqual(cp.returncode, 0, cp.stderr)

        task_log = (self.ws / "team" / "TASK_LOG.md").read_text(encoding="utf-8")
        self.assertIn("recovery_audit", task_log)
        self.assertIn("gateway-restart", task_log)

        incident_dir = self.ws / "data" / "incidents"
        files = list(incident_dir.glob("*.jsonl"))
        self.assertTrue(files)
        content = files[0].read_text(encoding="utf-8")
        self.assertIn("recovery-audit:gateway-restart:attempt", content)

    def test_task_log_failure_aborts(self):
        cp = self.run_sink({"RECOVERY_AUDIT_SIMULATE_TASK_LOG_FAIL": "1"})
        self.assertNotEqual(cp.returncode, 0)
        self.assertEqual(cp.returncode, 20)
        self.assertIn("task_log", cp.stderr)

    def test_incident_failure_aborts_with_fallback_diag(self):
        cp = self.run_sink({"RECOVERY_AUDIT_SIMULATE_INCIDENT_FAIL": "1"})
        self.assertNotEqual(cp.returncode, 0)
        self.assertEqual(cp.returncode, 21)
        self.assertIn("incident", cp.stderr)

        fallback = self.ws / "data" / "recovery" / "audit-failures.jsonl"
        self.assertTrue(fallback.exists())
        row = json.loads(fallback.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(row["sink"], "incident")

    def test_phase_scoped_incident_failure_only_trips_selected_phase(self):
        cp_attempt = self.run_sink({"RECOVERY_AUDIT_SIMULATE_INCIDENT_FAIL_PHASE": "success"}, phase="attempt")
        self.assertEqual(cp_attempt.returncode, 0, cp_attempt.stderr)

        cp_success = self.run_sink({"RECOVERY_AUDIT_SIMULATE_INCIDENT_FAIL_PHASE": "success"}, phase="success")
        self.assertEqual(cp_success.returncode, 21)
        self.assertIn("incident", cp_success.stderr)

    def test_fail_closed_prevents_unaudited_action_completion(self):
        marker = self.ws / "marker.txt"
        env = os.environ.copy()
        env["OPENCLAW_STATE_DIR"] = str(self.ws)
        env["OPENCLAW_DISABLE_INCIDENT_TELEGRAM"] = "1"
        env["RECOVERY_AUDIT_SIMULATE_TASK_LOG_FAIL"] = "1"

        action = (
            "python3 {script} --task-id 636 --action-class gateway-restart "
            "--detector gateway-health --phase attempt --severity warning "
            "--summary 'gateway auto-restart attempt' --detail 'guard_reason=allowed' "
            "&& echo ACTION_EXECUTED > {marker}"
        ).format(script=SCRIPT, marker=marker)
        cp = subprocess.run(["bash", "-lc", action], text=True, capture_output=True, env=env)
        self.assertNotEqual(cp.returncode, 0)
        self.assertFalse(marker.exists(), "action marker should not exist when audit fails")


if __name__ == "__main__":
    unittest.main()
