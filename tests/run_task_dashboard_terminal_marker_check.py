#!/usr/bin/env python3
"""Minimal deterministic check for T482 without pytest dependency."""

from scripts.task_dashboard_server import _render_time_progression_panel_html


def _base_progress(task_status: str) -> dict:
    return {
        "taskStatus": task_status,
        "taskStartMs": 1000,
        "taskStartIso": "1970-01-01T00:00:01Z",
        "taskLastUpdateMs": 2000,
        "taskLastUpdateIso": "1970-01-01T00:00:02Z",
        "windowStartMs": 1000,
        "windowEndMs": 5000,
        "windowMinutes": 1,
        "activeMinutes": 1,
        "totalEvents": 1,
        "minuteCounts": [[2000, 1]],
        "terminalTransitionMs": 3000,
        "terminalTransitionIso": "1970-01-01T00:00:03Z",
    }


def main() -> int:
    in_progress_html = _render_time_progression_panel_html(_base_progress("in-progress"))
    done_html = _render_time_progression_panel_html(_base_progress("done"))
    blocked_html = _render_time_progression_panel_html(_base_progress("blocked"))

    assert "title='terminal transition (" not in in_progress_html, "non-terminal status should not render red marker"
    assert "terminal transition (done)" in done_html, "done status should render red marker"
    assert "terminal transition (blocked)" in blocked_html, "blocked status should render red marker"

    print("PASS T482 terminal marker gate check")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
