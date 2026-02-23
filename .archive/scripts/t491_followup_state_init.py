#!/usr/bin/env python3
import json
from pathlib import Path

ROOT = Path('/home/ubuntu/.openclaw/workspace')
INP = ROOT / 'data/telegram/t490-digest.json'
OUT = ROOT / 'data/telegram/t491-followup-state.json'

rows = json.loads(INP.read_text())
state = {
  'version': 1,
  'threads': [
    {
      'threadId': r.get('threadId'),
      'status': 'open',
      'lastAction': 'digest_initialized',
      'updatedFromScore': r.get('score', 0)
    }
    for r in rows
  ]
}
OUT.write_text(json.dumps(state, indent=2) + '\n')
print(json.dumps({'count': len(state['threads'])}))
