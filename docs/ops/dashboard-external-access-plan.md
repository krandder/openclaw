# Secure External Access: ops.futarchy.ai

Date (UTC): 2026-02-24 (updated)
Task: T359
Target: `https://ops.futarchy.ai` → `http://100.71.71.17:3000`

## Architecture

```
Browser → Cloudflare Edge (TLS + Access auth)
         → Cloudflare Tunnel (outbound-only from host)
         → http://100.71.71.17:3000 (dashboard)
```

**DNS:** futarchy.ai nameservers are in AWS Route53.
**Auth:** Cloudflare Access (email OTP / identity provider).
**Tunnel:** `colony-ops` via `cloudflared` running as systemd user service.

---

## Setup (on claw host)

### Automated
```bash
bash infra/host/setup-cloudflared.sh
```

### Manual steps after script

#### 1. Route53 CNAME
In the AWS console (or CLI), add to the `futarchy.ai` hosted zone:

| Name | Type | Value |
|------|------|-------|
| `ops.futarchy.ai` | CNAME | `<TUNNEL_UUID>.cfargotunnel.com` |

The script prints the exact TUNNEL_UUID.

If `futarchy.ai` is also added to Cloudflare, you can skip Route53 and use:
```bash
cloudflared tunnel route dns colony-ops ops.futarchy.ai
```

#### 2. Cloudflare Access policy
In the [Cloudflare Zero Trust dashboard](https://one.dash.cloudflare.com/):

1. **Add application** → Self-hosted
   - Application name: `Colony Dashboard`
   - Domain: `ops.futarchy.ai`
2. **Policy** → Allow
   - Rule: Emails — add trusted email addresses
   - Session duration: 8 hours
3. **Save**

#### 3. Verify
- Unauthenticated visit to `https://ops.futarchy.ai` → Cloudflare Access login screen
- Authenticated visit → dashboard loads with staging banner
- Internal access via `http://100.71.71.17:3000` continues to work unchanged

---

## Infrastructure files

| File | Purpose |
|------|---------|
| `infra/host/cloudflared/config.yml` | Tunnel ingress config |
| `infra/host/systemd/cloudflared-tunnel.service` | Systemd user unit |
| `infra/host/setup-cloudflared.sh` | One-time setup script |

---

## Rollback (fast)

```bash
# Stop tunnel
systemctl --user stop cloudflared-tunnel.service
systemctl --user disable cloudflared-tunnel.service

# Remove Route53 CNAME (AWS console)
# Or disable Cloudflare Access app
```

Internal access remains unchanged.

---

## Previous analysis

### Why Cloudflare Tunnel + Access
1. No inbound ports opened on host (outbound-only connector).
2. Identity-based access control (email OTP, not just IP allowlists).
3. Fast rollback and low blast radius.
4. Audit logs for all access events.

### Alternatives considered
- **Tailscale Funnel** — simpler but Tailscale-dependent, friction for non-tailnet users.
- **Caddy/nginx + basic auth** — requires open ports, cert management, weaker auth.

### Threat model
- Primary threats: credential stuffing, leaked URL, brute-force, host exposure.
- Mitigations: no inbound listener, identity verification + OTP, email allowlist, short sessions.
