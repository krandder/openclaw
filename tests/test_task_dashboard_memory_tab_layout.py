from scripts.task_dashboard_server import HTML


def test_memory_and_global_search_are_in_memory_tab_not_overview():
    overview_start = HTML.index('<div id="tab-overview" class="tab">')
    overview_end = HTML.index('</div> <!-- /tab-overview -->')
    memory_start = HTML.index('<div id="tab-memory" class="tab">')
    memory_end = HTML.index('</div> <!-- /tab-memory -->')

    overview_block = HTML[overview_start:overview_end]
    memory_block = HTML[memory_start:memory_end]

    assert 'Memory search' not in overview_block
    assert 'Global search' not in overview_block
    assert 'Memory search' in memory_block
    assert 'Global search' in memory_block
