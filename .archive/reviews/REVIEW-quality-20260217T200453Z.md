# Review (Quality)

- Add a fixture-backed test for `scripts/task_recurring_blocker_enforce.py` that asserts: blocker_count=2, incident id is recorded, and the task transitions to `blocked` deterministically.
- Introduce a small schema validator for `.taskmaster/tasks/tasks.json` (assert `master.tasks` exists and ids are non-null) and fail fast with a clear error message when violated.
- Add an acceptance checklist entry for Context Guardian v2 to always run `tests/test_context_guardian_probe.py` and record the output in TASK_LOG to prevent silent regressions.
