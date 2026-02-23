#!/home/ubuntu/.openclaw/workspace/.venv-telegram/bin/python
from pathlib import Path
import json, sqlite3
from datetime import timezone
from telethon.sync import TelegramClient

root=Path('/home/ubuntu/.openclaw/workspace')
plan=json.loads((root/'data/telegram/t485-targeted-dm-ingest-plan.json').read_text())
secrets=Path('/home/ubuntu/.config/openclaw/secrets.env')
vals={}
for ln in secrets.read_text(encoding='utf-8',errors='ignore').splitlines():
    if '=' in ln and not ln.strip().startswith('#'):
        k,v=ln.split('=',1); vals[k.strip()]=v.strip()

api_id=int(vals['TELEGRAM_API_ID']); api_hash=vals['TELEGRAM_API_HASH']
session=str(root/'data/telegram_mtproto.session')
db=root/'data/telegram/telegram_backfill.db'

con=sqlite3.connect(db)
cur=con.cursor()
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

client=TelegramClient(session,api_id,api_hash)
client.connect()
if not client.is_user_authorized():
    raise SystemExit('NOT_AUTHORIZED')

results=[]
for t in (plan.get('targets') or [])[:5]:
    cid=str(t.get('chatId'))
    limit=int(t.get('limit') or 50)
    ins=0
    try:
        ent=client.get_entity(int(cid))
        for m in client.iter_messages(ent, limit=limit):
            ts=m.date.astimezone(timezone.utc).isoformat().replace('+00:00','Z') if m.date else ''
            cur.execute("INSERT OR IGNORE INTO messages(chat_id,msg_id,ts,sender_id,text,source) VALUES(?,?,?,?,?,?)",
                        (cid,str(m.id),ts,str(m.sender_id) if m.sender_id else None,(m.message or '')[:4000],'mtproto'))
            if cur.rowcount==1: ins+=1
        results.append({'chatId':cid,'inserted':ins,'limit':limit})
    except Exception as e:
        results.append({'chatId':cid,'inserted':0,'limit':limit,'error':str(e)})

con.commit()
total=cur.execute('SELECT COUNT(*) FROM messages').fetchone()[0]
con.close(); client.disconnect()

out={'targets':len(plan.get('targets') or []),'processed':len(results),'results':results,'dbTotalMessages':total}
(root/'data/telegram/t485-targeted-dm-ingest-result.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps({'processed':len(results),'dbTotalMessages':total}))
