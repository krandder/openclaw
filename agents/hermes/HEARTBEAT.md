# HEARTBEAT.md

# Keep this file empty (or with only comments) to skip heartbeat API calls.

# Add tasks below when you want the agent to check something periodically.

## Triage: workstreams, review, blocked (Hermes heartbeat)
- Read `scripts/task_dashboard_server.py` workstream payload via:
  ```bash
  python3 - <<'PY'
  import json
  from pathlib import Path

  state_file = Path('/home/ubuntu/.openclaw/workspace/data/task-dashboard/workstream-triage-lastcheck.json')
  tasks_file = Path('/home/ubuntu/.openclaw/workspace/.taskmaster/tasks/tasks.json')

  data = json.loads(tasks_file.read_text(encoding='utf-8'))
  tasks = [t for t in (data.get('master', {}).get('tasks', []) or []) if isinstance(t, dict)]

  def triage_stream(task):
      md = task.get('metadata') if isinstance(task.get('metadata'), dict) else {}
      return str(md.get('triageWave') or 'other')

  def status(task):
      return str(task.get('status', 'pending')).strip().lower()

  def blocker(task):
      return str(task.get('blocker') or task.get('stuckReason') or '').strip()

  review = [t for t in tasks if status(t) == 'review']
  blocked = [t for t in tasks if status(t) == 'blocked' and blocker(t)]

  streams = {}
  for t in tasks:
      ws = triage_stream(t)
      row = streams.setdefault(ws, {'done': 0, 'total': 0})
      row['total'] += 1
      if status(t) == 'done':
          row['done'] += 1

  milestones = []
  for ws, row in streams.items():
      done = row['done']
      total = row['total']
      for pct in (25, 50, 75, 100):
          need = (total * pct + 99) // 100
          if total and done >= need:
              milestones.append((ws, pct, done, total))

  curr = {
      'review': sorted([f"T{int(t['id'])}: {t.get('title')}" for t in review if t.get('id') is not None]),
      'blocked': sorted([f"T{int(t['id'])}: {t.get('title')} — {blocker(t)}" for t in blocked if t.get('id') is not None]),
      'milestones': sorted([f"{ws}:{pct}% ({done}/{total})" for ws, pct, done, total in milestones]),
  }

  prev = {}
  if state_file.exists():
      prev = json.loads(state_file.read_text(encoding='utf-8'))

  def diff_lines(name, curr_items, prev_items):
      curr_set = set(curr_items or [])
      prev_set = set((prev.get(name) or []))
      added = sorted(curr_set - prev_set)
      removed = sorted(prev_set - curr_set)
      out = []
      if added:
          out.append(f"- {name.title()} added: {', '.join(sorted(added))}")
      if removed:
          out.append(f"- {name.title()} resolved: {', '.join(sorted(removed))}")
      return out

  lines = []
  lines.extend(diff_lines('review', curr['review'], prev.get('review', [])))
  lines.extend(diff_lines('blocked', curr['blocked'], prev.get('blocked', [])))
  if curr['milestones'] and curr['milestones'] != prev.get('milestones', []):
      for m in curr['milestones']:
          if m not in set(prev.get('milestones', [])):
              ws, pct = m.split(':', 1)
              lines.append(f"- Milestone reached: {ws} now at {pct}")

  if not lines:
      print('- No triage changes since last check.')
  else:
      print('\n'.join(lines))

  state_file.write_text(json.dumps({'review': curr['review'], 'blocked': curr['blocked'], 'milestones': curr['milestones']}, sort_keys=True) + '\n', encoding='utf-8')
  PY
  ```
- Paste the bullet output into a short Telegram DM to Kas and include it unchanged.

