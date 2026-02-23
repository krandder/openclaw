from pathlib import Path
from telethon.sync import TelegramClient
from telethon.errors import SessionPasswordNeededError

secrets=Path('/home/ubuntu/.config/openclaw/secrets.env')
vals={}
for ln in secrets.read_text().splitlines():
    if '=' in ln and not ln.strip().startswith('#') and '=' in ln:
        k,v=ln.split('=',1); vals[k.strip()]=v.strip()
api_id=int(vals['TELEGRAM_API_ID'])
api_hash=vals['TELEGRAM_API_HASH']
phone=vals['TELEGRAM_PHONE']
session='/home/ubuntu/.openclaw/workspace/data/telegram_mtproto.session'

client=TelegramClient(session, api_id, api_hash)
client.connect()
if client.is_user_authorized():
    print('ALREADY_AUTHORIZED', flush=True)
    me=client.get_me(); print(f'ACCOUNT: {me.id} @{me.username}', flush=True)
    client.disconnect(); raise SystemExit(0)

sent=client.send_code_request(phone)
print('CODE_SENT', flush=True)
code=input('ENTER_CODE: ').strip()
try:
    client.sign_in(phone=phone, code=code, phone_code_hash=sent.phone_code_hash)
except SessionPasswordNeededError:
    print('NEED_2FA_PASSWORD', flush=True)
    pwd=input('ENTER_2FA_PASSWORD: ').strip()
    client.sign_in(password=pwd)
print('MTPROTO_LOGIN_OK', flush=True)
me=client.get_me(); print(f'ACCOUNT: {me.id} @{me.username}', flush=True)
client.disconnect()
