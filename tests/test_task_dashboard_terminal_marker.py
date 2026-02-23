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


def test_terminal_marker_hidden_for_non_terminal_status():
    html = _render_time_progression_panel_html(_base_progress("in-progress"))
    assert "title='terminal transition (" not in html


def test_terminal_marker_shown_for_done_or_blocked():
    done_html = _render_time_progression_panel_html(_base_progress("done"))
    blocked_html = _render_time_progression_panel_html(_base_progress("blocked"))
    assert "terminal transition (done)" in done_html
    assert "terminal transition (blocked)" in blocked_html
