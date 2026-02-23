#!/usr/bin/env python3
import argparse, json
from pathlib import Path

P = Path('/home/ubuntu/.openclaw/workspace/data/telegram/t491-followup-state.json')

ap = argparse.ArgumentParser()
ap.add_argument('--thread-id', required=True)
ap.add_argument('--status', required=True, choices=['open','waiting','done'])
args = ap.parse_args()

obj = json.loads(P.read_text())
updated = False
for t in obj.get('threads', []):
    if t.get('threadId') == args.thread_id:
        t['status'] = args.status
        t['lastAction'] = 'status_updated'
        updated = True
        break
if not updated:
    obj.setdefault('threads', []).append({'threadId': args.thread_id, 'status': args.status, 'lastAction': 'status_added', 'updatedFromScore': 0})
P.write_text(json.dumps(obj, indent=2) + '\n')
print(json.dumps({'updated': updated, 'threadId': args.thread_id, 'status': args.status, 'count': len(obj.get('threads', []))}))
