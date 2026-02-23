# Secrets Directory

This directory is encrypted with `git-crypt`. Files here are transparent for authorized users (with the GPG key) and encrypted blobs for everyone else.

## Contents (to populate from claw)

```
infra/secrets/
├── identity/          # OpenClaw identity keys
├── devices/           # Registered device credentials
├── openclaw.json      # Gateway config (API keys, channel configs, model policies)
└── env/               # Service environment files
    ├── task-dashboard.env       # DASH_TOKEN
    ├── codex-telegram.env       # Telegram bot token
    ├── claude-telegram.env      # @kasclaudebot token
    └── whatsapp.env             # WhatsApp config (optional)
```

## Setup

### First time (repo owner)

```bash
# Install git-crypt
brew install git-crypt   # macOS
apt install git-crypt    # Ubuntu

# Initialize (only once, already done if .gitattributes exists)
git-crypt init

# Export key for backup (store safely!)
git-crypt export-key /path/to/colony-git-crypt-key

# Add authorized GPG key
git-crypt add-gpg-user YOUR_GPG_KEY_ID
```

### On a new host (claw rebuild)

```bash
# Unlock with the exported key
git-crypt unlock /path/to/colony-git-crypt-key

# Or unlock via GPG (if your key is in the keyring)
git-crypt unlock
```

### Populating from existing claw

```bash
# From claw, copy secrets into the repo
cp -r ~/.openclaw/identity infra/secrets/identity/
cp -r ~/.openclaw/devices infra/secrets/devices/
cp ~/.openclaw/openclaw.json infra/secrets/openclaw.json
mkdir -p infra/secrets/env
cp ~/.config/openclaw/task-dashboard.env infra/secrets/env/
# ... other env files
```

After server rebuild, `setup.sh` will symlink or copy these to the right places.

## What NOT to put here

- Anything that can be regenerated (npm tokens, session cookies)
- Large binary blobs (database dumps — use backups instead)
- Temporary credentials (use env vars for those)
