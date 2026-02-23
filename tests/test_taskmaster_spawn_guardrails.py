import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "taskmaster_spawn.py"


def make_tasks_file(split_ids: list[int]) -> Path:
    payload = {
        "master": {
            "tasks": [
                {
                    "id": 10,
                    "title": "T10 — Parent",
                    "priority": "high",
                    "status": "in-progress",
                    "dependsOn": [1],
                    "splitTaskIds": split_ids,
                    "createdAtMs": 1,
                    "updatedAtMs": 1,
                }
            ]
        }
    }
    tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    with tmp:
        json.dump(payload, tmp)
    return Path(tmp.name)


class TaskmasterSpawnGuardrailsTests(unittest.TestCase):
    def run_cmd(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )

    def test_reused_split_count_mismatch_fails(self):
        tasks_file = make_tasks_file([11, 12])
        proc = self.run_cmd(
            "--tasks",
            str(tasks_file),
            "--parent-id",
            "10",
            "--child",
            "Lane A",
            "--dry-run",
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("Existing splitTaskIds count does not match --child count", proc.stderr)

    def test_session_key_overflow_fails(self):
        tasks_file = make_tasks_file([11])
        proc = self.run_cmd(
            "--tasks",
            str(tasks_file),
            "--parent-id",
            "10",
            "--child",
            "Lane A",
            "--session-key",
            "s1",
            "--session-key",
            "s2",
            "--dry-run",
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("Too many --session-key values", proc.stderr)


if __name__ == "__main__":
    unittest.main()
