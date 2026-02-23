#!/usr/bin/env python3
import os
import asyncio
from telethon import TelegramClient

API_ID = int(os.environ["TG_API_ID"])
API_HASH = os.environ["TG_API_HASH"]
PHONE = os.environ["TG_PHONE"]
SESSION = os.environ.get("TG_SESSION", "kas_user")

async def main():
    client = TelegramClient(SESSION, API_ID, API_HASH)
    await client.connect()
    if not await client.is_user_authorized():
        await client.send_code_request(PHONE)
        code = input("Enter Telegram OTP code: ").strip()
        try:
            await client.sign_in(PHONE, code)
        except Exception as e:
            if "SESSION_PASSWORD_NEEDED" in str(e):
                pw = input("Enter Telegram 2FA password: ").strip()
                await client.sign_in(password=pw)
            else:
                raise
    me = await client.get_me()
    print(f"Authorized as: id={me.id} username={me.username} name={(me.first_name or '')} {(me.last_name or '')}".strip())
    await client.disconnect()

if __name__ == "__main__":
    asyncio.run(main())
