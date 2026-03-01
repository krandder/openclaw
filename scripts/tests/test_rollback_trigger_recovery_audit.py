#!/usr/bin/env python3
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path("/home/ubuntu/.openclaw/workspace")
ROLLBACK_SCRIPT = ROOT / "scripts" / "rollback_trigger.py"


class RollbackTriggerRecoveryAuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.workspace = Path(self.tmp.name)
        (self.workspace / "scripts").mkdir(parents=True, exist_ok=True)
        (self.workspace / "team").mkdir(parents=True, exist_ok=True)
        (self.workspace / "data" / "recovery").mkdir(parents=True, exist_ok=True)

        for name in [
            "rollback_trigger.py",
            "recovery_guard.py",
            "recovery_audit_sink.py",
            "task_log_append.py",
            "incident.py",
        ]:
            os.symlink(ROOT / "scripts" / name, self.workspace / "scripts" / name)

        (self.workspace / "team" / "TASK_LOG.md").write_text("", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, extra_env: dict[str, str] | None = None):
        env = os.environ.copy()
        env["OPENCLAW_STATE_DIR"] = str(self.workspace)
        env["OPENCLAW_DISABLE_INCIDENT_TELEGRAM"] = "1"
        if extra_env:
            env.update(extra_env)

        return subprocess.run(
            [
                "python3",
                str(self.workspace / "scripts" / "rollback_trigger.py"),
                "--signal",
                "retrigger",
                "--action-id",
                "A-123",
                "--command-class",
                "gateway-restart",
                "--detector-id",
                "gateway-health",
                "--rollback-plan",
                "rollback-plan-v1",
                "--evidence",
                "health-check-failed",
            ],
            text=True,
            capture_output=True,
            env=env,
        )

    def test_success_writes_audit_sinks_and_executes(self):
        cp = self._run()
        self.assertEqual(cp.returncode, 0, cp.stderr)
        out = json.loads(cp.stdout)
        self.assertEqual(out["status"], "executed")

        task_log = (self.workspace / "team" / "TASK_LOG.md").read_text(encoding="utf-8")
        self.assertIn("recovery_audit", task_log)
        self.assertIn("rollback-retrigger", task_log)

        incident_files = list((self.workspace / "data" / "incidents").glob("*.jsonl"))
        self.assertTrue(incident_files)

        rollback_state = json.loads((self.workspace / "data" / "recovery" / "rollback-state.json").read_text(encoding="utf-8"))
        self.assertIn("A-123", rollback_state)

    def test_task_log_failure_aborts_and_prevents_state_mutation(self):
        cp = self._run({"RECOVERY_AUDIT_SIMULATE_TASK_LOG_FAIL": "1"})
        self.assertNotEqual(cp.returncode, 0)
        self.assertIn("audit sink failed", cp.stderr)

        self.assertFalse((self.workspace / "data" / "recovery" / "rollback-state.json").exists())
        self.assertFalse((self.workspace / "data" / "recovery" / "override-state.json").exists())
        self.assertFalse((self.workspace / "data" / "recovery" / "rollback-log.jsonl").exists())

    def test_incident_failure_aborts_with_fallback_diagnostics(self):
        cp = self._run({"RECOVERY_AUDIT_SIMULATE_INCIDENT_FAIL": "1"})
        self.assertNotEqual(cp.returncode, 0)
        self.assertIn("audit sink failed", cp.stderr)

        fallback = self.workspace / "data" / "recovery" / "audit-failures.jsonl"
        self.assertTrue(fallback.exists())
        row = json.loads(fallback.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(row["sink"], "incident")

        self.assertFalse((self.workspace / "data" / "recovery" / "rollback-state.json").exists())
        self.assertFalse((self.workspace / "data" / "recovery" / "override-state.json").exists())
        self.assertFalse((self.workspace / "data" / "recovery" / "rollback-log.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
