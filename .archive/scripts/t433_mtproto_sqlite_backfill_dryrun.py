#!/home/ubuntu/.openclaw/workspace/.venv-telegram/bin/python
from pathlib import Path
import json, sqlite3
from datetime import datetime, timezone
from telethon.sync import TelegramClient

ROOT = Path('/home/ubuntu/.openclaw/workspace')
SECRETS = Path('/home/ubuntu/.config/openclaw/secrets.env')
SESSION = ROOT / 'data/telegram_mtproto.session'
DB = ROOT / 'data/telegram/telegram_backfill.db'
OUT = ROOT / 'data/telegram/t433-mtproto-sqlite-dryrun-report.json'

vals = {}
for ln in SECRETS.read_text(encoding='utf-8', errors='ignore').splitlines():
    if '=' in ln and not ln.strip().startswith('#'):
        k, v = ln.split('=', 1)
        vals[k.strip()] = v.strip()

api_id = int(vals['TELEGRAM_API_ID'])
api_hash = vals['TELEGRAM_API_HASH']

con = sqlite3.connect(DB)
cur = con.cursor()
cur.execute("""CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  chat_id TEXT NOT NULL,
  msg_id TEXT NOT NULL,
  ts TEXT NOT NULL,
  sender_id TEXT,
  text TEXT,
  source TEXT NOT NULL DEFAULT 'mtproto',
  UNIQUE(chat_id,msg_id)
)""")
con.commit()

client = TelegramClient(str(SESSION), api_id, api_hash)
client.connect()
if not client.is_user_authorized():
    client.disconnect()
    raise SystemExit('NOT_AUTHORIZED')

dialogs = list(client.iter_dialogs(limit=5))
report_rows = []
inserted_total = 0
for d in dialogs:
    ent = d.entity
    chat_id = str(getattr(ent, 'id', ''))
    inserted = 0
    min_ts = None
    max_ts = None
    for m in client.iter_messages(ent, limit=20):
        ts = m.date.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z') if m.date else datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
        sender_id = str(m.sender_id) if m.sender_id is not None else None
        txt = (m.message or '')[:4000]
        cur.execute(
            "INSERT OR IGNORE INTO messages(chat_id,msg_id,ts,sender_id,text,source) VALUES(?,?,?,?,?,?)",
            (chat_id, str(m.id), ts, sender_id, txt, 'mtproto')
        )
        if cur.rowcount == 1:
            inserted += 1
            inserted_total += 1
        if min_ts is None or ts < min_ts:
            min_ts = ts
        if max_ts is None or ts > max_ts:
            max_ts = ts
    report_rows.append({
        'chatId': chat_id,
        'name': d.name,
        'insertedMessages': inserted,
        'dateRange': {'from': min_ts, 'to': max_ts}
    })

run_id = f"dryrun-{int(datetime.now(timezone.utc).timestamp())}"
cur.execute("INSERT OR REPLACE INTO ingest_runs(run_id,started_at,mode,notes) VALUES(?,?,?,?)", (run_id, datetime.now(timezone.utc).isoformat().replace('+00:00','Z'), 'mtproto_dryrun', 'bounded dialogs/messages'))
con.commit()

total_messages = cur.execute('SELECT COUNT(*) FROM messages').fetchone()[0]
con.close()
client.disconnect()

out = {
    'runId': run_id,
    'mode': 'mtproto_dryrun',
    'dialogsScanned': len(dialogs),
    'insertedTotal': inserted_total,
    'dbTotalMessages': total_messages,
    'coverage': report_rows,
}
OUT.write_text(json.dumps(out, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'report': str(OUT), 'insertedTotal': inserted_total, 'dialogsScanned': len(dialogs), 'dbTotalMessages': total_messages}))
