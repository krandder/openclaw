#!/home/ubuntu/.openclaw/workspace/.venv-telegram/bin/python
from pathlib import Path
import json
from datetime import datetime, timezone
from telethon.sync import TelegramClient

secrets=Path('/home/ubuntu/.config/openclaw/secrets.env')
vals={}
for ln in secrets.read_text(encoding='utf-8',errors='ignore').splitlines():
    if '=' in ln and not ln.strip().startswith('#'):
        k,v=ln.split('=',1); vals[k.strip()]=v.strip()

api_id=int(vals['TELEGRAM_API_ID'])
api_hash=vals['TELEGRAM_API_HASH']
session='/home/ubuntu/.openclaw/workspace/data/telegram_mtproto.session'
out_path=Path('/home/ubuntu/.openclaw/workspace/data/telegram/t433-mtproto-coverage-dryrun.json')

client=TelegramClient(session, api_id, api_hash)
client.connect()
if not client.is_user_authorized():
    raise SystemExit('NOT_AUTHORIZED')

rows=[]
for d in client.iter_dialogs(limit=20):
    ent=d.entity
    last_date=None
    if d.message and getattr(d.message,'date',None):
        last_date=d.message.date.astimezone(timezone.utc).isoformat().replace('+00:00','Z')
    rows.append({
        'chatId': str(getattr(ent,'id',None)),
        'name': d.name,
        'isGroup': bool(getattr(d,'is_group',False)),
        'isUser': bool(getattr(d,'is_user',False)),
        'unreadCount': int(getattr(d,'unread_count',0) or 0),
        'lastMessageAt': last_date,
    })

client.disconnect()
out={'ts':datetime.now(timezone.utc).isoformat().replace('+00:00','Z'),'mode':'mtproto_dryrun','dialogCount':len(rows),'dialogs':rows}
out_path.write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'out':str(out_path),'dialogCount':len(rows)}))
