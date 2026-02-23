#!/usr/bin/env python3
import json
from pathlib import Path

ROOT = Path('/home/ubuntu/.openclaw/workspace')
DRY = ROOT / 'data/telegram/t433-mtproto-sqlite-dryrun-report.json'
COV = ROOT / 'data/telegram/t433-coverage-summary.json'
OUT = ROOT / 'data/telegram/t433-acceptance-gate.json'

dry = json.loads(DRY.read_text()) if DRY.exists() else {}
cov = json.loads(COV.read_text()) if COV.exists() else {}

chat_cov = cov.get('chatCoverage', [])
search_samples = cov.get('searchableSamples', {})

dialogs_scanned = int(dry.get('dialogsScanned', 0) or 0)
inserted = int(dry.get('insertedTotal', 0) or 0)
total = int(cov.get('totalMessages', 0) or 0)

names = [str(r.get('name', '')).lower() for r in dry.get('coverage', [])]
has_jose = any('jose' in n for n in names)

checks = {
  'has_coverage_report': bool(chat_cov),
  'has_searchable_samples': any(len(v or []) > 0 for v in search_samples.values()),
  'dialogs_scanned_min5': dialogs_scanned >= 5,
  'inserted_messages_positive': inserted > 0 and total > 0,
  'includes_jose_group': has_jose,
}

out = {
  'checks': checks,
  'pass': all(checks.values()),
  'summary': {
    'dialogsScanned': dialogs_scanned,
    'insertedTotal': inserted,
    'totalMessages': total,
    'coveredChats': len(chat_cov),
    'hasJoseGroup': has_jose,
  }
}
OUT.write_text(json.dumps(out, indent=2) + '\n')
print(json.dumps(out))
