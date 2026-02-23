#!/usr/bin/env python3
from pathlib import Path
import json

out = {
  "secretsFile": "/home/ubuntu/.config/openclaw/secrets.env",
  "sessionFile": "/home/ubuntu/.openclaw/workspace/data/telegram_mtproto.session",
  "hasSecrets": False,
  "hasSession": False,
  "hasApiId": False,
  "hasApiHash": False,
  "hasPhone": False,
  "telethonImport": False,
  "connectOk": False,
  "authorized": False,
  "account": None,
  "error": None,
}

vals = {}
sp = Path(out["secretsFile"])
if sp.exists():
    out["hasSecrets"] = True
    for ln in sp.read_text(encoding='utf-8', errors='ignore').splitlines():
        if '=' in ln and not ln.strip().startswith('#'):
            k, v = ln.split('=', 1)
            vals[k.strip()] = v.strip()

out["hasApiId"] = bool(vals.get('TELEGRAM_API_ID'))
out["hasApiHash"] = bool(vals.get('TELEGRAM_API_HASH'))
out["hasPhone"] = bool(vals.get('TELEGRAM_PHONE'))
out["hasSession"] = Path(out["sessionFile"]).exists()

try:
    from telethon.sync import TelegramClient
    out["telethonImport"] = True
    if out["hasApiId"] and out["hasApiHash"] and out["hasSession"]:
        client = TelegramClient(out["sessionFile"], int(vals['TELEGRAM_API_ID']), vals['TELEGRAM_API_HASH'])
        client.connect()
        out["connectOk"] = True
        out["authorized"] = bool(client.is_user_authorized())
        if out["authorized"]:
            me = client.get_me()
            out["account"] = {"id": me.id, "username": me.username}
        client.disconnect()
except Exception as e:
    out["error"] = str(e)

print(json.dumps(out))
