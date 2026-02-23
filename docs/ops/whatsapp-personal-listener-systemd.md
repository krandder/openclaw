# WhatsApp Personal Listener (systemd)

This runs the Baileys-based personal WhatsApp inbox listener as a service.

## Prereq: one-time pairing

From workspace root:

```bash
cd /home/ubuntu/.openclaw/workspace
node scripts/wa_personal.mjs pair --phone <E164>
```

Complete linking on your phone:
- WhatsApp -> Settings -> Linked devices -> Link with phone number

Auth state is persisted at:
- `data/whatsapp/auth/`

## Configure env (optional)

Copy the example env file:

```bash
cd /home/ubuntu/.openclaw/workspace
cp .env.whatsapp.example .env.whatsapp
# edit .env.whatsapp
```

## Install service (recommended: systemd --user)

This keeps everything unprivileged and avoids writing to /etc.

```bash
systemctl --user daemon-reload
systemctl --user enable --now whatsapp-personal-listener.service
```

Service unit lives at:
- `~/.config/systemd/user/whatsapp-personal-listener.service`

### Check logs (user service)

```bash
journalctl --user -u whatsapp-personal-listener.service -f
```

## Install service (alternative: system service)

If you really want a machine-wide service:

```bash
sudo cp systemd/whatsapp-personal-listener.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now whatsapp-personal-listener.service
```

Logs:

```bash
sudo journalctl -u whatsapp-personal-listener.service -f
```

## Output files

Inbound messages (JSONL) are appended to:
- `data/whatsapp/inbox.jsonl`

Tail locally:

```bash
node scripts/wa_personal.mjs tail --n 50
```

## Stop / reset

Stop:

```bash
sudo systemctl stop whatsapp-personal-listener.service
```

Reset auth state (forces re-pairing):

```bash
rm -rf data/whatsapp/auth
```

