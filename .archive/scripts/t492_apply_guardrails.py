#!/usr/bin/env python3
import json
from pathlib import Path

ROOT = Path('/home/ubuntu/.openclaw/workspace')
RANKED = ROOT / 'data/telegram/t489-ranked-threads.json'
FOLLOW = ROOT / 'data/telegram/t491-followup-state.json'
RULES = ROOT / 'data/telegram/t492-guardrails.json'
OUT = ROOT / 'data/telegram/t492-guardrail-eval.json'

ranked = json.loads(RANKED.read_text())
follow = json.loads(FOLLOW.read_text())
rules = json.loads(RULES.read_text())
status_map = {t['threadId']: t['status'] for t in follow.get('threads', [])}
min_score = rules['noiseSuppression']['minScoreToSurface']
dep = set(rules['policy']['deprioritizeStatuses'])

kept, suppressed = [], []
for r in ranked:
    st = status_map.get(r['threadId'], 'open')
    if r.get('score', 0) < min_score or st in dep:
        suppressed.append({'threadId': r['threadId'], 'score': r.get('score', 0), 'status': st})
    else:
        kept.append({'threadId': r['threadId'], 'score': r.get('score', 0), 'status': st})

out = {
    'autoReplyEnabled': rules['policy']['autoReplyEnabled'],
    'requiresHumanApproval': rules['policy']['requiresHumanApproval'],
    'kept': kept,
    'suppressed': suppressed
}
OUT.write_text(json.dumps(out, indent=2) + '\n')
print(json.dumps({'kept': len(kept), 'suppressed': len(suppressed), 'autoReplyEnabled': out['autoReplyEnabled']}))
