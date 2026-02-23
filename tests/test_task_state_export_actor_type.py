import unittest

from scripts.task_state_export import _infer_actor_type


class TaskStateExportActorTypeTests(unittest.TestCase):
    def test_task_log_source_maps_to_cron(self):
        self.assertEqual(_infer_actor_type(source="task_log"), "cron")

    def test_dashboard_source_maps_to_human(self):
        self.assertEqual(_infer_actor_type(source="dashboard"), "human")

    def test_subagent_session_key_maps_to_agent(self):
        self.assertEqual(
            _infer_actor_type(session_key="agent:coder:subagent:abc"),
            "agent",
        )


if __name__ == "__main__":
    unittest.main()
