import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import progress_ping_delta


class TestProgressPingDeltaSuppression(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)

        self.tasks_json = self.base / "tasks.json"
        self.task_log = self.base / "TASK_LOG.md"
        self.state_path = self.base / "progress_ping_state.json"
        self.entity_registry = self.base / "ENTITY_REGISTRY.json"

        self.tasks_json.write_text(
            json.dumps({"master": {"tasks": [{"id": 1, "status": "in-progress", "title": "Sample"}]}}),
            encoding="utf-8",
        )
        self.task_log.write_text("", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def _patch_paths(self):
        return patch.multiple(
            progress_ping_delta,
            TASKS_JSON=self.tasks_json,
            TASK_LOG=self.task_log,
            STATE_PATH=self.state_path,
            ENTITY_REGISTRY_PATH=self.entity_registry,
        )

    def test_context_suppression_rate_limited_within_ttl(self):
        with self._patch_paths(), patch.object(progress_ping_delta, "_context_guard_level", return_value="COMPACT"):
            with patch("time.time", return_value=1_000_000):
                with patch("builtins.print") as p1:
                    rc1 = progress_ping_delta.main()

            with patch("time.time", return_value=1_000_100):
                with patch("builtins.print") as p2:
                    rc2 = progress_ping_delta.main()

        self.assertEqual(rc1, 0)
        self.assertEqual(rc2, 0)
        first_msg = "\n".join(str(call.args[0]) for call in p1.call_args_list)
        second_msg = "\n".join(str(call.args[0]) for call in p2.call_args_list)
        self.assertIn("context guard level=COMPACT", first_msg)
        self.assertEqual("NO_REPLY", second_msg.strip())

    def test_context_suppression_emits_again_after_ttl(self):
        with self._patch_paths(), patch.object(progress_ping_delta, "_context_guard_level", return_value="EMERGENCY"):
            with patch("time.time", return_value=2_000_000):
                with patch("builtins.print"):
                    rc1 = progress_ping_delta.main()

            with patch("time.time", return_value=2_000_000 + progress_ping_delta.SUPPRESSION_TTL_SECONDS + 1):
                with patch("builtins.print") as p2:
                    rc2 = progress_ping_delta.main()

        self.assertEqual(rc1, 0)
        self.assertEqual(rc2, 0)
        second_msg = "\n".join(str(call.args[0]) for call in p2.call_args_list)
        self.assertIn("context guard level=EMERGENCY", second_msg)

    def test_clear_level_resets_suppression_level_to_clear(self):
        self.state_path.write_text(
            json.dumps(
                {
                    "msgHash": "old",
                    "suppression": {
                        "level": "COMPACT",
                        "lastEmittedAtEpoch": 3_000_000,
                        "updatedAt": "2026-01-01T00:00:00+00:00",
                    },
                }
            ),
            encoding="utf-8",
        )

        with self._patch_paths(), patch.object(progress_ping_delta, "_context_guard_level", return_value=None):
            with patch("builtins.print"):
                rc = progress_ping_delta.main()

        self.assertEqual(rc, 0)
        state = json.loads(self.state_path.read_text(encoding="utf-8"))
        self.assertEqual(state["suppression"]["level"], "CLEAR")


if __name__ == "__main__":
    unittest.main()
