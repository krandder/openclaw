#!/usr/bin/env python3
import json
from pathlib import Path

ROOT = Path('/home/ubuntu/.openclaw/workspace')
INP = ROOT / 'data/telegram/t488-normalized-from-raw.json'
W = ROOT / 'data/telegram/t489-ranking-weights.json'
OUT = ROOT / 'data/telegram/t489-ranked-threads.json'

weights = json.loads(W.read_text())['weights']
rows = json.loads(INP.read_text())


def score(r):
    s = 0
    f = r.get('features', {})
    if f.get('hasMention'):
        s += weights['hasMention']
    if f.get('unread'):
        s += weights['unread']
    hints = set(f.get('priorityHints', []))
    if 'incident' in hints:
        s += weights['hint_incident']
    if 'deadline_today' in hints:
        s += weights['hint_deadline_today']
    if 'requires_response' in hints:
        s += weights['hint_requires_response']
    s += weights['threadType_group'] if r.get('threadType') == 'group' else weights['threadType_dm']
    return s

for r in rows:
    r['score'] = score(r)

rows.sort(key=lambda r: (-r['score'], r['ts']), reverse=False)
# deterministic final tie pass
rows = sorted(rows, key=lambda r: (-r['score'], r['ts'], r['threadId']))
OUT.write_text(json.dumps(rows, indent=2) + '\n')
print(json.dumps({'count': len(rows), 'topThread': rows[0]['threadId'] if rows else None}))
