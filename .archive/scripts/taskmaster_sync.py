#!/usr/bin/env python3
import json
from pathlib import Path

ROOT = Path('/home/ubuntu/.openclaw/workspace')
TM_PATH = ROOT / '.taskmaster' / 'tasks' / 'tasks.json'
TASKS_MD = ROOT / 'TASKS.md'

STATUS_DONE = {'done', 'completed', 'closed'}


def main() -> int:
    data = json.loads(TM_PATH.read_text())
    tasks = data.get('master', {}).get('tasks', [])
    tasks = sorted(tasks, key=lambda t: (int(t.get('id', 0)), str(t.get('title', ''))))

    lines = []
    lines.append('# TASKS.md')
    lines.append('')
    lines.append('<!-- Auto-generated from .taskmaster/tasks/tasks.json by scripts/taskmaster_sync.py -->')
    lines.append('')
    lines.append('## Open Tasks')

    if not tasks:
        lines.append('- (no tasks found in Taskmaster)')
    else:
        for t in tasks:
            task_id = t.get('id')
            title = str(t.get('title', '')).strip() or f'Task {task_id}'
            status = str(t.get('status', 'pending')).strip().lower()
            mark = 'x' if status in STATUS_DONE else ' '
            prio = str(t.get('priority', '')).strip().lower()
            extra = f' (status: {status}'
            if prio:
                extra += f', priority: {prio}'
            extra += ')'
            lines.append(f'- [{mark}] T{task_id} — {title}{extra}')

    lines.append('')
    TASKS_MD.write_text('\n'.join(lines))
    print(f'synced {len(tasks)} tasks to {TASKS_MD}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
