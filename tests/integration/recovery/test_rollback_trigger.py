import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ROLLBACK_SCRIPT = ROOT / "scripts" / "rollback_trigger.py"
OVERRIDE_SCRIPT = ROOT / "scripts" / "recovery_override.py"


def _env(workspace: Path, extra: dict[str, str] | None = None) -> dict[str, str]:
    env = os.environ.copy()
    env["OPENCLAW_STATE_DIR"] = str(workspace)
    env["OPENCLAW_DISABLE_INCIDENT_TELEGRAM"] = "1"
    if extra:
        env.update(extra)
    return env


def _ensure_guard_state(path: Path) -> None:
    state = path / "data" / "recovery" / "watchdog-recovery-state.json"
    state.parent.mkdir(parents=True, exist_ok=True)
    if not state.exists():
        state.write_text(json.dumps({"actions": {}, "safeMode": {"active": False, "reason": None, "updatedAt": 0}}), encoding="utf-8")


def _ensure_team_log(path: Path) -> None:
    team_log = path / "team" / "TASK_LOG.md"
    team_log.parent.mkdir(parents=True, exist_ok=True)
    if not team_log.exists():
        team_log.write_text("", encoding="utf-8")


class RollbackTriggerIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace = Path(tempfile.mkdtemp(prefix="t638_"))
        (self.workspace / "scripts").mkdir(parents=True)
        for name in [
            "recovery_guard.py",
            "recovery_audit_sink.py",
            "task_log_append.py",
            "incident.py",
        ]:
            src = ROOT / "scripts" / name
            (self.workspace / "scripts" / name).symlink_to(src)
        _ensure_guard_state(self.workspace)
        _ensure_team_log(self.workspace)
        (self.workspace / "data" / "recovery").mkdir(parents=True, exist_ok=True)
        (self.workspace / "data" / "recovery" / "override-state.json").write_text(json.dumps({
            "nextAllowedOverrideAt": 0,
            "hiddenRetryGuard": False,
            "rollbackCooldownUntil": 0,
        }), encoding="utf-8")
        (self.workspace / "data" / "recovery" / "rollback-state.json").write_text("{}", encoding="utf-8")

    def tearDown(self) -> None:
        import shutil

        shutil.rmtree(self.workspace, ignore_errors=True)

    def _run_override(self) -> dict[str, object]:
        proc = subprocess.run(
            [
                "python3",
                str(OVERRIDE_SCRIPT),
                "forceRecover",
                "--operator-id",
                "hermes",
                "--operator-role",
                "hermes",
                "--reason",
                "Manual restart after failing watchdog action.",
                "--incident-id",
                "INC-ROLLBACK",
                "--target-detector-id",
                "gateway-health",
                "--action-class",
                "restart",
                "--expected-rollback-plan",
                "rollback-plan",
            ],
            capture_output=True,
            text=True,
            env=_env(self.workspace),
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def _run_trigger(self, action_id: str, signal: str, evidence: list[str] | None = None, double_open_count: int | None = None):
        args = [
            "python3",
            str(ROLLBACK_SCRIPT),
            "--signal",
            signal,
            "--action-id",
            action_id,
            "--command-class",
            "restart",
            "--detector-id",
            "gateway-health",
            "--rollback-plan",
            "rollback-plan",
        ]
        if evidence:
            for ev in evidence:
                args.extend(["--evidence", ev])
        if double_open_count is not None:
            args.extend(["--double-open-count", str(double_open_count)])
        proc = subprocess.run(args, capture_output=True, text=True, env=_env(self.workspace))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def test_override_aborts_fail_closed_when_audit_fails(self):
        baseline_state = json.loads((self.workspace / "data" / "recovery" / "override-state.json").read_text(encoding="utf-8"))
        guard_before = json.loads((self.workspace / "data" / "recovery" / "watchdog-recovery-state.json").read_text(encoding="utf-8"))

        proc = subprocess.run(
            [
                "python3",
                str(OVERRIDE_SCRIPT),
                "forceRecover",
                "--operator-id",
                "hermes",
                "--operator-role",
                "hermes",
                "--reason",
                "Manual restart after failing watchdog action.",
                "--incident-id",
                "INC-ROLLBACK",
                "--target-detector-id",
                "gateway-health",
                "--action-class",
                "restart",
                "--expected-rollback-plan",
                "rollback-plan",
            ],
            capture_output=True,
            text=True,
            env=_env(self.workspace, {"RECOVERY_AUDIT_SIMULATE_TASK_LOG_FAIL": "1"}),
        )

        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("audit sink failed", proc.stderr)

        state_after = json.loads((self.workspace / "data" / "recovery" / "override-state.json").read_text(encoding="utf-8"))
        self.assertEqual(state_after, baseline_state, "override state must not mutate when audit fails")

        guard_after = json.loads((self.workspace / "data" / "recovery" / "watchdog-recovery-state.json").read_text(encoding="utf-8"))
        self.assertEqual(guard_after["safeMode"], guard_before["safeMode"], "safe-mode must stay unchanged when audit fails")

        override_log = self.workspace / "data" / "recovery" / "override-log.jsonl"
        self.assertFalse(override_log.exists(), "manual override log must not be written when audit fails")

    def test_retrigger_triggers_rollback(self):
        override = self._run_override()
        action_id = override["commandId"]
        result = self._run_trigger(action_id, "retrigger", ["gateway failed again"])
        self.assertEqual(result["status"], "executed")
        state = json.loads((self.workspace / "data" / "recovery" / "override-state.json").read_text(encoding="utf-8"))
        self.assertTrue(state["hiddenRetryGuard"])
        rollback_log = (self.workspace / "data" / "recovery" / "rollback-log.jsonl").read_text().splitlines()
        last = json.loads(rollback_log[-1])
        self.assertEqual(last["signal"], "retrigger")

    def test_new_detector_rolls_back(self):
        override = self._run_override()
        action_id = override["commandId"]
        result = self._run_trigger(action_id, "new-detector", ["{\"detector\":\"session-lock\",\"details\":\"stuck lock\"}"])
        self.assertEqual(result["status"], "executed")
        rollback_state = json.loads((self.workspace / "data" / "recovery" / "rollback-state.json").read_text(encoding="utf-8"))
        entry = rollback_state[action_id]
        self.assertEqual(entry["signal"], "new-detector")
        self.assertIn("session-lock", entry["evidence"][0])

    def test_double_open_idempotent(self):
        override = self._run_override()
        action_id = override["commandId"]
        first = subprocess.run(
            [
                "python3",
                str(ROLLBACK_SCRIPT),
                "--signal",
                "double-open",
                "--action-id",
                action_id,
                "--command-class",
                "restart",
                "--detector-id",
                "gateway-health",
                "--rollback-plan",
                "rollback-plan",
                "--double-open-count",
                "2",
            ],
            capture_output=True,
            text=True,
            env=_env(self.workspace),
        )
        self.assertEqual(first.returncode, 0, first.stderr)
        second = subprocess.run(
            [
                "python3",
                str(ROLLBACK_SCRIPT),
                "--signal",
                "double-open",
                "--action-id",
                action_id,
                "--command-class",
                "restart",
                "--detector-id",
                "gateway-health",
                "--rollback-plan",
                "rollback-plan",
                "--double-open-count",
                "2",
            ],
            capture_output=True,
            text=True,
            env=_env(self.workspace),
        )
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertIn("ignored", second.stdout)

    def test_paused_state_and_escalation(self):
        override = self._run_override()
        action_id = override["commandId"]
        result = self._run_trigger(action_id, "retrigger", ["retrigger evidence"])
        self.assertEqual(result["guardState"], "rollback-paused")
        state = json.loads((self.workspace / "data" / "recovery" / "override-state.json").read_text(encoding="utf-8"))
        self.assertTrue(state["hiddenRetryGuard"])
        guard = json.loads((self.workspace / "data" / "recovery" / "watchdog-recovery-state.json").read_text(encoding="utf-8"))
        self.assertTrue(guard["safeMode"]["active"])
        task_log = (self.workspace / "team" / "TASK_LOG.md").read_text()
        self.assertIn("rollback-trigger:retrigger", task_log)

    def test_trigger_aborts_fail_closed_when_audit_fails(self):
        override = self._run_override()
        action_id = override["commandId"]
        guard_before = json.loads((self.workspace / "data" / "recovery" / "watchdog-recovery-state.json").read_text(encoding="utf-8"))
        proc = subprocess.run(
            [
                "python3",
                str(ROLLBACK_SCRIPT),
                "--signal",
                "retrigger",
                "--action-id",
                action_id,
                "--command-class",
                "restart",
                "--detector-id",
                "gateway-health",
                "--rollback-plan",
                "rollback-plan",
            ],
            capture_output=True,
            text=True,
            env=_env(self.workspace, {"RECOVERY_AUDIT_SIMULATE_INCIDENT_FAIL": "1"}),
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("audit sink failed", proc.stderr)

        rollback_state = json.loads((self.workspace / "data" / "recovery" / "rollback-state.json").read_text(encoding="utf-8"))
        self.assertNotIn(action_id, rollback_state)
        guard_after = json.loads((self.workspace / "data" / "recovery" / "watchdog-recovery-state.json").read_text(encoding="utf-8"))
        self.assertEqual(guard_after["safeMode"], guard_before["safeMode"], "safe-mode must stay unchanged when audit fails")


if __name__ == "__main__":
    unittest.main()
