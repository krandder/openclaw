#!/usr/bin/env python3
import argparse
import asyncio
import json
import os
import sqlite3
import sys
from pathlib import Path

OUT_DB = Path('/home/ubuntu/.openclaw/workspace/data/telegram/telegram_backfill.db')
SESSION = Path('/home/ubuntu/.openclaw/workspace/data/telegram_mtproto.session')


def upsert_meta(cur, key, value):
    cur.execute("INSERT OR REPLACE INTO backfill_meta(k,v) VALUES(?,?)", (key, value))


def ensure_db():
    OUT_DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(OUT_DB)
    cur = con.cursor()
    cur.execute('CREATE TABLE IF NOT EXISTS backfill_meta (k TEXT PRIMARY KEY, v TEXT NOT NULL)')
    upsert_meta(cur, 'bootstrap', 'ok')
    con.commit()
    return con


async def verify_session():
    from telethon import TelegramClient

    api_id = int(os.environ['TELEGRAM_API_ID'])
    api_hash = os.environ['TELEGRAM_API_HASH']
    phone = os.environ.get('TELEGRAM_PHONE', '')

    client = TelegramClient(str(SESSION), api_id, api_hash)
    await client.connect()
    authorized = await client.is_user_authorized()
    info = {'authorized': bool(authorized), 'phoneConfigured': bool(phone)}

    if authorized:
        me = await client.get_me()
        info.update({
            'userId': getattr(me, 'id', None),
            'username': getattr(me, 'username', None),
        })
    await client.disconnect()
    return info


async def fetch_sample(dialogs_limit: int, messages_limit: int):
    from telethon import TelegramClient

    api_id = int(os.environ['TELEGRAM_API_ID'])
    api_hash = os.environ['TELEGRAM_API_HASH']
    client = TelegramClient(str(SESSION), api_id, api_hash)
    await client.connect()

    dialogs = []
    async for d in client.iter_dialogs(limit=dialogs_limit):
        dialogs.append(d)

    con = ensure_db()
    cur = con.cursor()
    cur.execute('CREATE TABLE IF NOT EXISTS mt_threads (tg_chat_id INTEGER PRIMARY KEY, title TEXT, chat_type TEXT, last_message_ts TEXT)')
    cur.execute('CREATE TABLE IF NOT EXISTS mt_messages (tg_chat_id INTEGER, tg_message_id INTEGER, ts TEXT, from_me INTEGER, text TEXT)')

    inserted_messages = 0
    for d in dialogs:
        ent = d.entity
        chat_id = getattr(ent, 'id', None)
        if chat_id is None:
            continue
        title = getattr(d, 'name', '') or ''
        if getattr(ent, 'megagroup', False) or getattr(ent, 'broadcast', False):
            chat_type = 'supergroup'
        elif getattr(ent, 'bot', False) or getattr(ent, 'username', None):
            chat_type = 'private'
        else:
            chat_type = 'private'
        cur.execute('INSERT OR REPLACE INTO mt_threads(tg_chat_id,title,chat_type,last_message_ts) VALUES(?,?,?,?)', (chat_id, title, chat_type, None))

        async for m in client.iter_messages(d, limit=messages_limit):
            txt = getattr(m, 'message', None) or ''
            ts = m.date.isoformat().replace('+00:00', 'Z') if getattr(m, 'date', None) else None
            cur.execute('INSERT INTO mt_messages(tg_chat_id,tg_message_id,ts,from_me,text) VALUES(?,?,?,?,?)', (chat_id, int(m.id), ts, 1 if getattr(m, 'out', False) else 0, txt))
            inserted_messages += 1

    upsert_meta(cur, 'sample_dialogs_limit', str(dialogs_limit))
    upsert_meta(cur, 'sample_messages_limit', str(messages_limit))
    con.commit()
    await client.disconnect()

    return {'dialogsFetched': len(dialogs), 'messagesInserted': inserted_messages, 'db': str(OUT_DB)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--verify-session', action='store_true')
    parser.add_argument('--fetch-sample', action='store_true')
    parser.add_argument('--dialogs-limit', type=int, default=5)
    parser.add_argument('--messages-limit', type=int, default=20)
    args = parser.parse_args()

    try:
        import telethon  # noqa: F401
        telethon_ok = True
    except Exception:
        telethon_ok = False

    env_ok = all(os.getenv(k) for k in ['TELEGRAM_API_ID', 'TELEGRAM_API_HASH', 'TELEGRAM_PHONE'])

    if not telethon_ok:
        print(json.dumps({
            'ok': False,
            'reason': 'missing_dependency',
            'missing': ['telethon'],
            'envOk': env_ok,
            'sessionExists': SESSION.exists(),
            'next': 'pip install telethon'
        }))
        sys.exit(2)

    con = ensure_db()
    cur = con.cursor()

    if args.verify_session:
        if not env_ok:
            print(json.dumps({'ok': False, 'reason': 'missing_env', 'envOk': env_ok}))
            sys.exit(3)
        try:
            info = asyncio.run(verify_session())
            upsert_meta(cur, 'session_verified', 'true' if info.get('authorized') else 'false')
            con.commit()
            print(json.dumps({'ok': True, 'db': str(OUT_DB), 'bootstrap': 'ok', 'verify': info}))
            return
        except Exception as e:
            upsert_meta(cur, 'session_verified', 'error')
            con.commit()
            print(json.dumps({'ok': False, 'reason': 'verify_failed', 'error': str(e), 'db': str(OUT_DB)}))
            sys.exit(4)

    if args.fetch_sample:
        if not env_ok:
            print(json.dumps({'ok': False, 'reason': 'missing_env', 'envOk': env_ok}))
            sys.exit(3)
        try:
            sample = asyncio.run(fetch_sample(args.dialogs_limit, args.messages_limit))
            print(json.dumps({'ok': True, 'db': str(OUT_DB), 'bootstrap': 'ok', 'sample': sample}))
            return
        except Exception as e:
            print(json.dumps({'ok': False, 'reason': 'fetch_failed', 'error': str(e), 'db': str(OUT_DB)}))
            sys.exit(5)

    print(json.dumps({'ok': True, 'db': str(OUT_DB), 'bootstrap': 'ok'}))


if __name__ == '__main__':
    main()
