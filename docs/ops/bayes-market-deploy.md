# Bayes Market Deployment Runbook (`bayes.futarchy.ai`)

> Detailed DNS + Cloudflare public routing procedure: `apps/bayes-market/docs/t581-dns-cloudflare-tunnel-public-runbook.md`

## Goal

Expose Bayes market service publicly at:

- `https://bayes.futarchy.ai`

without Cloudflare Access login redirect.

## Runtime

- Service binary: `python3 apps/bayes-market/backend/server.py`
- Local bind: `127.0.0.1:3200`
- Systemd unit source: `infra/host/systemd/bayes-market.service`

## 1) Install service

```bash
mkdir -p ~/.config/systemd/user
cp /home/ubuntu/.openclaw/workspace/infra/host/systemd/bayes-market.service \
   ~/.config/systemd/user/bayes-market.service
cp /home/ubuntu/.openclaw/workspace/infra/secrets/env/bayes-market.env.example \
   ~/.config/openclaw/bayes-market.env
chmod 600 ~/.config/openclaw/bayes-market.env
systemctl --user daemon-reload
systemctl --user enable --now bayes-market.service
systemctl --user status bayes-market.service --no-pager
curl -sS http://127.0.0.1:3200/healthz
```

## 2) Cloudflare tunnel routing

Current host tunnel service: `cloudflared-hermes.service` (system-level, token mode).

Required external actions:

1. Add hostname route in Cloudflare tunnel config/dashboard:
   - `bayes.futarchy.ai` -> `http://127.0.0.1:3200`
2. Ensure Access policy for this hostname is public/bypass (no login page).
3. Publish DNS for `bayes.futarchy.ai` (if not auto-managed by tunnel route).

## 3) Verification

```bash
bash /home/ubuntu/.openclaw/workspace/scripts/bayes_public_route_probe.sh
```

Pass criteria:

- DNS for `bayes.futarchy.ai` resolves.
- `GET https://bayes.futarchy.ai/healthz` returns `200`.
- response is health JSON from `bayes-market` (not Cloudflare Access login HTML).

## 4) Rollback

```bash
systemctl --user disable --now bayes-market.service
```

and remove/disable Cloudflare hostname route for `bayes.futarchy.ai`.

## Notes

If DNS/tunnel permissions are unavailable on this host session, keep service running locally and hand off edge changes to the Cloudflare owner with this runbook + probe evidence.
