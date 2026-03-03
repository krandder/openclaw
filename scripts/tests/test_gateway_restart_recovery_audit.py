#!/usr/bin/env python3
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "gateway-restart"
REAL_SCRIPTS = Path("/home/ubuntu/.openclaw/workspace/scripts")


class GatewayRestartRecoveryAuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = Path(self.tmp.name)
        (self.ws / "scripts").mkdir(parents=True, exist_ok=True)
        (self.ws / "team").mkdir(parents=True, exist_ok=True)
        (self.ws / "data" / "recovery").mkdir(parents=True, exist_ok=True)
        (self.ws / "team" / "TASK_LOG.md").write_text("", encoding="utf-8")

        for name in ["recovery_audit_sink.py", "task_log_append.py", "incident.py"]:
            os.symlink(REAL_SCRIPTS / name, self.ws / "scripts" / name)

        self.calls = self.ws / "calls.log"
        self.fake_bin = self.ws / "fake-bin"
        self.fake_bin.mkdir(parents=True, exist_ok=True)
        self._write_fake("systemctl", """#!/usr/bin/env bash
set -euo pipefail
echo "systemctl $*" >> "${CALLS_LOG}"
if [[ "${1:-}" == "--user" && "${2:-}" == "status" ]]; then
  echo "openclaw-gateway.service - fake"
fi
exit 0
""")
        self._write_fake("curl", """#!/usr/bin/env bash
exit 0
""")
        self._write_fake("pgrep", """#!/usr/bin/env bash
exit 1
""")
        self._write_fake("kill", """#!/usr/bin/env bash
exit 0
""")
        self._write_fake("sleep", """#!/usr/bin/env bash
exit 0
""")

    def tearDown(self):
        self.tmp.cleanup()

    def _write_fake(self, name: str, content: str) -> None:
        p = self.fake_bin / name
        p.write_text(content, encoding="utf-8")
        p.chmod(0o755)

    def _run(self, extra_env: dict | None = None):
        env = os.environ.copy()
        env["OPENCLAW_STATE_DIR"] = str(self.ws)
        env["OPENCLAW_DISABLE_INCIDENT_TELEGRAM"] = "1"
        env["CALLS_LOG"] = str(self.calls)
        env["PATH"] = f"{self.fake_bin}:{env['PATH']}"
        if extra_env:
            env.update(extra_env)
        cp = subprocess.run(
            ["bash", str(SCRIPT), "--no-approve"],
            text=True,
            capture_output=True,
            env=env,
        )
        return cp

    def test_manual_restart_writes_audit_sinks(self):
        cp = self._run()
        self.assertEqual(cp.returncode, 0, cp.stderr)

        task_log = (self.ws / "team" / "TASK_LOG.md").read_text(encoding="utf-8")
        self.assertIn("recovery_audit", task_log)
        self.assertIn("gateway-restart-manual", task_log)

        inc_files = list((self.ws / "data" / "incidents").glob("*.jsonl"))
        self.assertTrue(inc_files)
        inc_content = inc_files[0].read_text(encoding="utf-8")
        self.assertIn("recovery-audit:gateway-restart-manual:attempt", inc_content)
        self.assertIn("recovery-audit:gateway-restart-manual:success", inc_content)

        calls = self.calls.read_text(encoding="utf-8")
        self.assertIn("systemctl --user stop openclaw-gateway.service", calls)
        self.assertIn("systemctl --user start openclaw-gateway.service", calls)

    def test_task_log_failure_aborts_before_restart(self):
        cp = self._run({"RECOVERY_AUDIT_SIMULATE_TASK_LOG_FAIL": "1"})
        self.assertEqual(cp.returncode, 70)
        self.assertIn("FAIL-CLOSED", cp.stderr)

        if self.calls.exists():
            calls = self.calls.read_text(encoding="utf-8")
        else:
            calls = ""
        self.assertNotIn("openclaw-gateway.service", calls)

    def test_incident_failure_aborts_before_restart_with_fallback_diag(self):
        cp = self._run({"RECOVERY_AUDIT_SIMULATE_INCIDENT_FAIL": "1"})
        self.assertEqual(cp.returncode, 70)
        self.assertIn("FAIL-CLOSED", cp.stderr)

        if self.calls.exists():
            calls = self.calls.read_text(encoding="utf-8")
        else:
            calls = ""
        self.assertNotIn("openclaw-gateway.service", calls)

        fallback = self.ws / "data" / "recovery" / "audit-failures.jsonl"
        self.assertTrue(fallback.exists())
        row = json.loads(fallback.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(row["sink"], "incident")

    def test_success_phase_incident_failure_fails_closed_after_restart(self):
        cp = self._run({"RECOVERY_AUDIT_SIMULATE_INCIDENT_FAIL_PHASE": "success"})
        self.assertEqual(cp.returncode, 70)
        self.assertIn("FAIL-CLOSED", cp.stderr)

        calls = self.calls.read_text(encoding="utf-8") if self.calls.exists() else ""
        self.assertIn("systemctl --user stop openclaw-gateway.service", calls)
        self.assertIn("systemctl --user start openclaw-gateway.service", calls)

        fallback = self.ws / "data" / "recovery" / "audit-failures.jsonl"
        self.assertTrue(fallback.exists())
        row = json.loads(fallback.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(row["sink"], "incident")
        self.assertEqual(row["phase"], "success")


if __name__ == "__main__":
    unittest.main()
