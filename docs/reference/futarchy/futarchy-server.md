# Futarchy Server & Deployment

## Futarchy API Server (separate box from this colony)

- **Host**: `56.125.238.240` (AWS EC2, Ubuntu)
- **SSH from CEO Mac**: `ssh -i ~/.ssh/futarchy-deploy ubuntu@56.125.238.240`
- **SSH key on CEO Mac**: `/Users/kas/.ssh/futarchy-deploy` (ed25519)
- **Public key**: `ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIAjnZjAn7EGQkkkG8mTU7Edy+TlEosJPdwkpA4y1mSqC futarchy-deploy`
- **User**: `ubuntu`
- **AWS Instance ID**: `i-0f8ce2910ea456e4f` (label: `[STAG] Backend`)

## GitHub

- **Repo**: `futarchy-fi/agents` (https://github.com/futarchy-fi/agents)
- **Webhook ID**: `597864623` (push events to `https://api.futarchy.ai/hooks/github`)

## Server Layout

| Path | Purpose |
|------|---------|
| `/opt/futarchy/agents/` | Git repo clone |
| `/opt/futarchy/agents/.venv/` | Python 3.11 virtualenv |
| `/opt/futarchy/data/futarchy_state.json` | API state file |
| `/opt/futarchy/agents/deploy/` | CD scripts (webhook.py, deploy.sh) |
| `/etc/futarchy-webhook.env` | Webhook secret (root-only) |
| `/etc/caddy/Caddyfile` | Caddy reverse proxy config |
| `/etc/systemd/system/futarchy.service` | API systemd unit (uvicorn on :8000) |
| `/etc/systemd/system/futarchy-webhook.service` | Webhook listener (python on :9000) |

## Services

| Service | Port | What |
|---------|------|------|
| `futarchy.service` | `:8000` | FastAPI/uvicorn API server |
| `futarchy-webhook.service` | `:9000` | GitHub webhook listener (stdlib python) |
| `caddy` | `:443/:80` | TLS + reverse proxy for `api.futarchy.ai` |

## CD Pipeline

```
Push to main on futarchy-fi/agents
  → GitHub webhook POST to https://api.futarchy.ai/hooks/github
  → Caddy routes /hooks/* to webhook.py on :9000
  → Validates HMAC-SHA256 signature
  → Runs deploy.sh:
    → git fetch origin main && git reset --hard origin/main
    → pip install -r requirements.txt (only if changed)
    → sudo systemctl restart futarchy.service
```

## Domains

- `api.futarchy.ai` — Caddy serves this, reverse proxies to :8000 (and /hooks/* to :9000)
- `futarchy.ai` — NOT configured on this server (different DNS/host needed)

## This Colony Box vs Futarchy Box

- **This box** (colony, `56.125.38.221` / Tailscale `100.71.71.17`): runs OpenClaw agent colony
- **Futarchy box** (`56.125.238.240`): runs the Futarchy API and CD pipeline
- They are separate EC2 instances, separate repos, separate concerns

## DNS (Route53)

- **Hosted Zone**: `Z06245071W0416XAM4JIS` (futarchy.ai)
- **AWS CLI**: authenticated as `KelvinAdmin` on CEO Mac (`aws route53 ...`)
- **Domain registrar**: GoDaddy, nameservers pointed to Route53

| Record | Type | Value |
|--------|------|-------|
| `futarchy.ai` | A | `56.125.238.240` |
| `api.futarchy.ai` | A | `56.125.238.240` |
| `ops.futarchy.ai` | A | `56.125.38.221` (colony box) |
| `sale.futarchy.ai` | A | `56.125.38.221` (colony box) |
| `townhall.futarchy.ai` | A | `56.125.38.221` (colony box) |

## Caddy TLS

- Caddy auto-provisions Let's Encrypt certs for all domains in the Caddyfile
- Current Caddyfile serves both `api.futarchy.ai` and `futarchy.ai`
- `/hooks/*` → webhook listener (:9000), everything else → API (:8000)
