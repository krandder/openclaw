#!/usr/bin/env python3
"""Passive requested-vs-actual model mismatch monitor.

Reads existing session metadata + session jsonl transcripts and reports when a session's
configured/requested model differs from the model that actually produced assistant output.
No synthetic LLM calls are made.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

WORKSPACE = Path('/home/ubuntu/.openclaw/workspace')
DEFAULT_SESSIONS_PATH = Path('/home/ubuntu/.openclaw/agents/main/sessions/sessions.json')
DEFAULT_OUT_DIR = WORKSPACE / 'data' / 'models'
DEFAULT_EVENTS_PATH = DEFAULT_OUT_DIR / 'mismatch_events.jsonl'
DEFAULT_SUMMARY_PATH = DEFAULT_OUT_DIR / 'mismatch_summary.json'


def _normalize_model(v: Optional[str]) -> Optional[str]:
    if not v or not isinstance(v, str):
        return None
    s = v.strip()
    if not s:
        return None
    if '/' in s:
        s = s.split('/')[-1]
    return s


def _normalize_provider(v: Optional[str]) -> Optional[str]:
    if not v or not isinstance(v, str):
        return None
    s = v.strip().lower()
    return s or None


def _iter_recent_assistant_messages(session_file: Path, max_messages: int) -> List[Dict[str, Any]]:
    if not session_file.exists():
        return []
    rows = []
    for line in session_file.read_text(encoding='utf-8', errors='ignore').splitlines():
        try:
            row = json.loads(line)
        except Exception:
            continue
        if row.get('type') != 'message':
            continue
        msg = row.get('message') or {}
        if msg.get('role') != 'assistant':
            continue
        rows.append(row)
    if max_messages > 0:
        rows = rows[-max_messages:]
    return rows


def _load_sessions(sessions_path: Path) -> Dict[str, Any]:
    return json.loads(sessions_path.read_text(encoding='utf-8'))


def _event_key(e: Dict[str, Any]) -> str:
    return '|'.join([
        str(e.get('sessionKey', '')),
        str(e.get('messageId', '')),
        str(e.get('expectedProvider', '')),
        str(e.get('expectedModel', '')),
        str(e.get('actualProvider', '')),
        str(e.get('actualModel', '')),
    ])


def _load_existing_event_keys(events_path: Path) -> set[str]:
    keys: set[str] = set()
    if not events_path.exists():
        return keys
    for line in events_path.read_text(encoding='utf-8', errors='ignore').splitlines():
        try:
            row = json.loads(line)
            keys.add(_event_key(row))
        except Exception:
            continue
    return keys


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--max-messages', type=int, default=40, help='recent assistant messages per session')
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--sessions-path', default=str(DEFAULT_SESSIONS_PATH), help='path to sessions.json metadata file')
    parser.add_argument('--events-path', default=str(DEFAULT_EVENTS_PATH), help='path to mismatch events jsonl file')
    parser.add_argument('--summary-path', default=str(DEFAULT_SUMMARY_PATH), help='path to mismatch summary json file')
    args = parser.parse_args()

    sessions_path = Path(args.sessions_path)
    events_path = Path(args.events_path)
    summary_path = Path(args.summary_path)
    out_dir = summary_path.parent

    out_dir.mkdir(parents=True, exist_ok=True)
    events_path.parent.mkdir(parents=True, exist_ok=True)
    now_ms = int(time.time() * 1000)
    now_iso = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now_ms / 1000))

    sessions = _load_sessions(sessions_path)
    existing_keys = _load_existing_event_keys(events_path)

    checked_sessions = 0
    checked_messages = 0
    new_events: List[Dict[str, Any]] = []

    for session_key, meta in sessions.items():
        if not isinstance(meta, dict):
            continue
        session_file_raw = meta.get('sessionFile')
        if not session_file_raw:
            continue
        session_file = Path(session_file_raw)
        expected_provider = _normalize_provider(meta.get('modelProvider'))
        expected_model = _normalize_model(meta.get('model'))

        checked_sessions += 1
        for row in _iter_recent_assistant_messages(session_file, args.max_messages):
            checked_messages += 1
            msg = (row.get('message') or {})
            actual_provider = _normalize_provider(msg.get('provider'))
            actual_model = _normalize_model(msg.get('model'))

            # Skip non-LLM mirrors and empty model/provider rows.
            if actual_provider in {'openclaw'}:
                continue
            if not actual_model and not actual_provider:
                continue

            provider_mismatch = bool(expected_provider and actual_provider and expected_provider != actual_provider)
            model_mismatch = bool(expected_model and actual_model and expected_model != actual_model)
            if not (provider_mismatch or model_mismatch):
                continue

            ev = {
                'ts': now_iso,
                'tsMs': now_ms,
                'sessionKey': session_key,
                'sessionId': meta.get('sessionId'),
                'messageId': row.get('id'),
                'messageTimestamp': row.get('timestamp'),
                'expectedProvider': expected_provider,
                'expectedModel': expected_model,
                'actualProvider': actual_provider,
                'actualModel': actual_model,
                'providerMismatch': provider_mismatch,
                'modelMismatch': model_mismatch,
            }
            key = _event_key(ev)
            if key in existing_keys:
                continue
            existing_keys.add(key)
            new_events.append(ev)

    if not args.dry_run and new_events:
        with events_path.open('a', encoding='utf-8') as f:
            for ev in new_events:
                f.write(json.dumps(ev, ensure_ascii=False) + '\n')

    summary = {
        'ts': now_iso,
        'tsMs': now_ms,
        'checkedSessions': checked_sessions,
        'checkedMessages': checked_messages,
        'newMismatches': len(new_events),
        'eventsPath': str(events_path),
        'notes': 'Passive-only scan; no synthetic model probes.',
    }
    if not args.dry_run:
        summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
