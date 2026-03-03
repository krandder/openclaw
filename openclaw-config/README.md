# openclaw-config

Canonical OpenClaw config repo scaffold.

- Config file: `openclaw.json5`
- Intended env: `OPENCLAW_CONFIG_PATH=/home/ubuntu/.openclaw/workspace/openclaw-config/openclaw.json5`

## Secrets policy (T222)

- Config must reference secrets as `${ENV_VAR}` placeholders only.
- Runtime secrets must live in `/etc/openclaw/env` with mode `0600`.
- Use `./validate_required_env.sh` to fail fast if required env vars are missing.

Create env file:

```bash
sudo install -d -m 700 /etc/openclaw
sudo install -m 600 openclaw.env.example /etc/openclaw/env
sudoedit /etc/openclaw/env
```

## Wiring OPENCLAW_CONFIG_PATH + EnvironmentFile (systemd)

Install a user service drop-in pointing gateway to this repo-backed config and env file:

```bash
./install-openclaw-config-path.sh /home/ubuntu/.openclaw/workspace/openclaw-config/openclaw.json5 /etc/openclaw/env
```

Then restart and verify:

```bash
set -a; source /etc/openclaw/env; set +a
./validate_required_env.sh
systemctl --user restart openclaw-gateway.service
openclaw status
```
