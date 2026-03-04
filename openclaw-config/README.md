# openclaw-config

OpenClaw gateway configuration.

- Config file: `openclaw.json5`
- Env var: `OPENCLAW_CONFIG_PATH=/home/ubuntu/.openclaw/workspace/openclaw-config/openclaw.json5`

## Secrets

Config references secrets as `${ENV_VAR}` placeholders. Runtime secrets live in `/etc/openclaw/env` (mode `0600`).

Required env vars: `TELEGRAM_BOT_TOKEN`, `OPENCLAW_GATEWAY_TOKEN`, `VOYAGE_API_KEY`, `CEREBRAS_API_KEY`.

Validate with: `./validate_required_env.sh`

## Wiring (systemd)

```bash
./install-openclaw-config-path.sh
systemctl --user restart openclaw-gateway.service
openclaw status
```
