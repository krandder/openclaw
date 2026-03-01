import json
import os
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[2]
OVERRIDE_SCRIPT = ROOT / "scripts" / "recovery_override.py"


class RecoveryOverrideTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = TemporaryDirectory()
        self.workspace = Path(self.tempdir.name)
        (self.workspace / "scripts").mkdir(parents=True)
        for name in ["recovery_guard.py", "recovery_audit_sink.py", "task_log_append.py", "incident.py"]:
            src = ROOT / "scripts" / name
            (self.workspace / "scripts" / name).symlink_to(src)
        (self.workspace / "team").mkdir(parents=True)
        (self.workspace / "team" / "TASK_LOG.md").write_text("[]", encoding="utf-8")
        (self.workspace / "data" / "incidents").mkdir(parents=True)
        (self.workspace / "data" / "recovery").mkdir(parents=True)
        # Provide minimal guard state so set-safe-mode can write
        (self.workspace / "data" / "recovery" / "watchdog-recovery-state.json").write_text(
            json.dumps({"actions": {}, "safeMode": {"active": False, "reason": None, "updatedAt": 0}}),
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def _env(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        env = os.environ.copy()
        env["OPENCLAW_STATE_DIR"] = str(self.workspace)
        env["OPENCLAW_DISABLE_INCIDENT_TELEGRAM"] = "1"
        if extra:
            env.update(extra)
        return env

    def _run(self, args: list[str], expect_success: bool = True, env_extra: dict[str, str] | None = None):
        cmd = ["python3", str(OVERRIDE_SCRIPT), *args]
        proc = subprocess.run(cmd, capture_output=True, text=True, env=self._env(env_extra))
        if expect_success:
            self.assertEqual(proc.returncode, 0, f"stderr={proc.stderr!r}\nstdout={proc.stdout!r}")
            return json.loads(proc.stdout)
        self.assertNotEqual(proc.returncode, 0)
        return proc

    def test_pause_requires_incident(self):
        result = self._run([
            "pauseAutomation",
            "--operator-id",
            "ops",
            "--operator-role",
            "hermes",
            "--reason",
            "A" * 30,
        ], expect_success=False)
        self.assertIn("requires incident reference", result.stderr)

    def test_reason_length(self):
        result = self._run([
            "pauseAutomation",
            "--operator-id",
            "ops",
            "--operator-role",
            "hermes",
            "--reason",
            "short",
            "--incident-id",
            "INC-1",
        ], expect_success=False)
        self.assertIn("reason must be at least", result.stderr)

    def test_pause_sets_state(self):
        before = time.time()
        payload = self._run([
            "pauseAutomation",
            "--operator-id",
            "ops",
            "--operator-role",
            "hermes",
            "--reason",
            "Investigating heuristics regression in gateway.",
            "--incident-id",
            "INC-999",
            "--expected-resume-window",
            "120",
        ])
        state = json.loads((self.workspace / "data" / "recovery" / "override-state.json").read_text(encoding="utf-8"))
        self.assertTrue(state["hiddenRetryGuard"])
        self.assertTrue(state["nextAllowedOverrideAt"] >= before)
        guard = json.loads((self.workspace / "data" / "recovery" / "watchdog-recovery-state.json").read_text(encoding="utf-8"))
        self.assertTrue(guard["safeMode"]["active"])
        self.assertEqual(payload["command"], "pauseAutomation")

    def test_resume_clears_state(self):
        self._run([
            "pauseAutomation",
            "--operator-id",
            "ops",
            "--operator-role",
            "hermes",
            "--reason",
            "Locking automations down for verification reasons.",
            "--incident-id",
            "INC-555",
        ])
        payload = self._run([
            "resumeAutomation",
            "--operator-id",
            "ops",
            "--operator-role",
            "hermes",
            "--reason",
            "Resetting to automation after mitigation.",
            "--incident-id",
            "INC-555",
        ])
        guard = json.loads((self.workspace / "data" / "recovery" / "watchdog-recovery-state.json").read_text(encoding="utf-8"))
        self.assertFalse(guard["safeMode"]["active"])
        self.assertEqual(payload["command"], "resumeAutomation")

    def test_force_cooldown(self):
        self._run([
            "forceRecover",
            "--operator-id",
            "ops",
            "--operator-role",
            "hermes",
            "--reason",
            "Manually restarting gateway after stern supervision.",
            "--incident-id",
            "INC-101",
            "--target-detector-id",
            "gateway-health",
            "--action-class",
            "restart",
            "--expected-rollback-plan",
            "rollback-1",
        ])
        second = self._run([
            "forceRecover",
            "--operator-id",
            "ops",
            "--operator-role",
            "hermes",
            "--reason",
            "Additional forced restart again.",
            "--incident-id",
            "INC-102",
            "--target-detector-id",
            "gateway-health",
            "--action-class",
            "restart",
            "--expected-rollback-plan",
            "rollback-2",
        ], expect_success=False)
        self.assertIn("cooldown active", second.stderr)

    def test_force_logs_entry(self):
        self._run([
            "forceRecover",
            "--operator-id",
            "ops",
            "--operator-role",
            "hermes",
            "--reason",
            "Issuing force because of hung detectors.",
            "--incident-id",
            "INC-120",
            "--target-detector-id",
            "lane-stall",
            "--action-class",
            "restart",
            "--expected-rollback-plan",
            "rollback-1",
            "--validation-evidence",
            "latency spike",
        ])
        log_lines = (self.workspace / "data" / "recovery" / "override-log.jsonl").read_text(encoding="utf-8").strip().splitlines()
        self.assertEqual(len(log_lines), 1)
        entry = json.loads(log_lines[0])
        self.assertEqual(entry["command"], "forceRecover")
        self.assertIn("validationEvidence", entry["details"])

    def test_audit_failure_is_fail_closed_before_state_mutation(self):
        result = self._run([
            "pauseAutomation",
            "--operator-id",
            "ops",
            "--operator-role",
            "hermes",
            "--reason",
            "Investigating heuristics regression in gateway.",
            "--incident-id",
            "INC-404",
        ], expect_success=False, env_extra={"RECOVERY_AUDIT_SIMULATE_TASK_LOG_FAIL": "1"})
        self.assertIn("audit sink failed", result.stderr)

        guard = json.loads((self.workspace / "data" / "recovery" / "watchdog-recovery-state.json").read_text(encoding="utf-8"))
        self.assertFalse(guard["safeMode"]["active"], "safe-mode must not toggle when audit fails")
        self.assertFalse((self.workspace / "data" / "recovery" / "override-state.json").exists())
        self.assertFalse((self.workspace / "data" / "recovery" / "override-log.jsonl").exists())

    def test_incident_audit_failure_is_fail_closed_with_fallback_diagnostics(self):
        result = self._run([
            "pauseAutomation",
            "--operator-id",
            "ops",
            "--operator-role",
            "hermes",
            "--reason",
            "Incident sink outage while attempting pause.",
            "--incident-id",
            "INC-405",
        ], expect_success=False, env_extra={"RECOVERY_AUDIT_SIMULATE_INCIDENT_FAIL": "1"})
        self.assertIn("audit sink failed", result.stderr)

        guard = json.loads((self.workspace / "data" / "recovery" / "watchdog-recovery-state.json").read_text(encoding="utf-8"))
        self.assertFalse(guard["safeMode"]["active"], "safe-mode must stay unchanged when incident sink fails")
        self.assertFalse((self.workspace / "data" / "recovery" / "override-state.json").exists())
        self.assertFalse((self.workspace / "data" / "recovery" / "override-log.jsonl").exists())

        fallback = self.workspace / "data" / "recovery" / "audit-failures.jsonl"
        self.assertTrue(fallback.exists())
        row = json.loads(fallback.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(row["sink"], "incident")


if __name__ == "__main__":
    unittest.main()
