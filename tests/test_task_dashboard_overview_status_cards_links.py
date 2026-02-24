from pathlib import Path


def test_overview_status_counter_cards_are_links_to_tasks_with_status_filter():
    js = Path('scripts/task_dashboard_app.js').read_text()
    assert 'setTaskStatusFilter' in js
    assert "return `<div class=\"row\">" in js

    fn_start = js.index('function renderStatusCountCards(countsMap)')
    fn_end = js.index('\n\nfunction applyActivityFilters()', fn_start)
    fn_body = js[fn_start:fn_end]

    # Counter cards should be anchors pointing at /?tab=tasks&status=...
    assert '<a class="card"' in fn_body
    assert '?tab=tasks&status=' in fn_body

    # Ensure legacy onclick button implementation is no longer present
    assert 'onclick="setTaskStatusFilter' in fn_body
    assert 'class="card" onclick="setTaskStatusFilter' not in fn_body
