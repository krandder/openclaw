#!/usr/bin/env python3
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path('/home/ubuntu/.openclaw/workspace')
INP = ROOT / 'data/telegram/t488-raw-sample.json'
OUT = ROOT / 'data/telegram/t488-normalized-from-raw.json'


def iso(ts: int) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat().replace('+00:00', 'Z')


def normalize(msg: dict) -> dict:
    chat = msg.get('chat', {})
    sender = msg.get('from', {})
    chat_id = str(chat.get('id'))
    is_group = str(chat.get('type', '')).lower() in {'group', 'supergroup'}
    thread_id = f"group:{chat_id}" if is_group else f"dm:{sender.get('id')}"
    text = msg.get('text') or msg.get('caption') or ''
    mention = '@you' in text.lower()
    hints = []
    if mention:
        hints.append('mention')
    if 'incident' in text.lower():
        hints.append('incident')
    if '?' in text:
        hints.append('requires_response')
    return {
        'threadId': thread_id,
        'threadType': 'group' if is_group else 'dm',
        'chatId': chat_id,
        'messageId': str(msg.get('message_id')),
        'replyToMessageId': str((msg.get('reply_to_message') or {}).get('message_id')) if msg.get('reply_to_message') else None,
        'ts': iso(int(msg.get('date'))),
        'sender': {
            'id': str(sender.get('id')),
            'display': sender.get('first_name') or sender.get('username') or 'unknown',
            'isSelf': False,
        },
        'text': text,
        'features': {
            'hasMention': mention,
            'unread': True,
            'priorityHints': hints,
        },
    }


def main() -> int:
    raw = json.loads(INP.read_text(encoding='utf-8'))
    out = [normalize(m) for m in raw]
    OUT.write_text(json.dumps(out, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'in': str(INP), 'out': str(OUT), 'count': len(out)}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
