#!/usr/bin/env python3
from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VALIDATOR = ROOT / "scripts" / "subagent_benchmark_validate.py"


def run_validator(payload: dict):
    with tempfile.NamedTemporaryFile("w", delete=False, suffix=".json") as f:
        json.dump(payload, f)
        path = f.name
    p = subprocess.run(["python3", str(VALIDATOR), path], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return p.returncode, (p.stdout or "").strip()


class SubagentBenchmarkSchemaTest(unittest.TestCase):
    def base(self):
        return {
            "runId": "run-2026-02-16-1",
            "taskId": "T251",
            "agentLabel": "researcher",
            "status": "ok",
            "summary": ["Did the work", "Produced deliverable"],
            "deliverables": [{"kind": "note", "ref": "summary.md"}],
            "timingsMs": {"startedAtMs": 1, "endedAtMs": 11, "durationMs": 10},
            "tokenUsage": {"input": 10, "output": 5, "total": 15},
            "errors": []
        }

    def test_valid_payload(self):
        rc, out = run_validator(self.base())
        self.assertEqual(rc, 0)
        self.assertIn("VALID", out)

    def test_missing_required_field(self):
        p = self.base()
        del p["summary"]
        rc, out = run_validator(p)
        self.assertNotEqual(rc, 0)
        self.assertIn("missing:summary", out)

    def test_invalid_status(self):
        p = self.base()
        p["status"] = "running"
        rc, out = run_validator(p)
        self.assertNotEqual(rc, 0)
        self.assertIn("status", out)


if __name__ == "__main__":
    unittest.main()
