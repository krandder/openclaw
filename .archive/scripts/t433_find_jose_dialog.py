#!/home/ubuntu/.openclaw/workspace/.venv-telegram/bin/python
from pathlib import Path
import json
from telethon.sync import TelegramClient

ROOT=Path('/home/ubuntu/.openclaw/workspace')
SECRETS=Path('/home/ubuntu/.config/openclaw/secrets.env')
OUT=ROOT/'data/telegram/t433-jose-dialog-scan.json'
SESSION=ROOT/'data/telegram_mtproto.session'

vals={}
for ln in SECRETS.read_text(encoding='utf-8',errors='ignore').splitlines():
    if '=' in ln and not ln.strip().startswith('#'):
        k,v=ln.split('=',1); vals[k.strip()]=v.strip()

client=TelegramClient(str(SESSION), int(vals['TELEGRAM_API_ID']), vals['TELEGRAM_API_HASH'])
client.connect()
if not client.is_user_authorized():
    raise SystemExit('NOT_AUTHORIZED')

matches=[]
scanned=0
for d in client.iter_dialogs(limit=200):
    scanned += 1
    name=(d.name or '')
    if 'jose' in name.lower():
        matches.append({'chatId': str(getattr(d.entity,'id',None)), 'name': name, 'isGroup': bool(getattr(d,'is_group',False)), 'isUser': bool(getattr(d,'is_user',False))})

client.disconnect()
out={'scanned':scanned,'matchCount':len(matches),'matches':matches}
OUT.write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'out':str(OUT),'scanned':scanned,'matchCount':len(matches)}))
