# Task dashboard access model

## Option A: Tailscale (recommended for this instance)

The systemd unit binds to `DASH_BIND` (typically the instance Tailscale IP) and serves on `DASH_PORT`.

Browse:
- http://<tailscale-ip>:3000/

## Option B: SSH tunnel (most restrictive)

Bind the dashboard to loopback on the server:
- set `DASH_BIND=127.0.0.1`

From your laptop:

```bash
ssh -N -L 3000:127.0.0.1:3000 ubuntu@<server-host>
```

Then browse locally:
- http://127.0.0.1:3000/

## Auth header

Write endpoints require a token:
- Set `DASH_TOKEN` in `~/.config/openclaw/task-dashboard.env` (chmod 600)
- Send header:
  - `X-Auth-Token: <token>`

Avoid putting tokens in URLs.
