#!/usr/bin/env python3
import json
from pathlib import Path

ROOT = Path('/home/ubuntu/.openclaw/workspace')
INP = ROOT / 'data/telegram/t489-ranked-threads.json'
OUT = ROOT / 'data/telegram/t490-digest.json'

rows = json.loads(INP.read_text())
out = []
for r in rows[:10]:
    txt = (r.get('text') or '').strip()
    hints = ','.join(r.get('features', {}).get('priorityHints', []))
    urgency = 'high' if r.get('score', 0) >= 80 else 'medium' if r.get('score', 0) >= 40 else 'low'
    out.append({
        'threadId': r.get('threadId'),
        'actor': r.get('sender', {}).get('display'),
        'issue': txt[:120],
        'requestedAction': 'review_and_reply' if '?' in txt or 'ack' in txt.lower() else 'monitor',
        'urgency': urgency,
        'score': r.get('score', 0),
        'hints': hints,
    })

OUT.write_text(json.dumps(out, indent=2) + '\n')
print(json.dumps({'count': len(out), 'top': out[0]['threadId'] if out else None}))
