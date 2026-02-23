# Secure External Access Plan for Dashboards (:3000 / :3001)

Date (UTC): 2026-02-18
Task: T359
Targets:
- http://100.71.71.17:3000/
- http://100.71.71.17:3001/

## Executive decision
**Recommend Option A: Cloudflare Tunnel + Cloudflare Access (email allowlist or IdP group policy).**

Why this wins:
1. No inbound ports need to be opened on the host (preserves SSH/control-plane safety).
2. Strong identity-based access control (beyond IP allowlists).
3. Fast rollback and low blast radius (disable Access app or tunnel route).
4. Good ops ergonomics and auditability for trusted-user access.

---

## Ranked options (best → worst for this use case)

### 1) Option A — Cloudflare Tunnel + Access (**recommended**)
**Security:** High. Private origin, outbound-only connector, identity gate.  
**Operability:** High. Easy onboarding/revocation, no home/office IP dependency.  
**Cost/complexity:** Medium.

Risks/tradeoffs:
- Trust in Cloudflare as edge/control point.
- Need to protect Cloudflare account and enforce MFA.

### 2) Option C — Tailscale Funnel/Serve variants
**Security:** High if users are in tailnet (Serve). Funnel is public edge and needs policy hardening.  
**Operability:** Medium for non-technical external users (must install/auth Tailscale unless Funnel used).  
**Cost/complexity:** Medium.

Risks/tradeoffs:
- UX friction for trusted external users not already on tailnet.
- Policy mistakes can expose broader tailnet paths if misconfigured.

### 3) Option B — Reverse proxy + TLS + basic auth + IP allowlist
**Security:** Medium (depends heavily on source IP stability + secret hygiene).  
**Operability:** Low/Medium (IP churn, cert renewal, firewall complexity).  
**Cost/complexity:** Medium/High ongoing.

Risks/tradeoffs:
- Inbound exposure and misconfiguration risk increase.
- Basic auth is weaker/less auditable than identity-aware access.

---

## Threat notes
- Primary threats: credential stuffing, leaked URL, brute-force, accidental overexposure, host attack path expansion.
- Controls in recommended design:
  - No inbound listener published on host.
  - Access policy requires identity verification + optional OTP/MFA.
  - Explicit allowlist (emails/groups) and short session durations.
  - Cloudflare logs for auth and access events.

---

## Recommended implementation (Option A)

### Prereqs
- Cloudflare-managed domain (example: `example.com`).
- Cloudflare account with MFA enabled.
- `cloudflared` installed on host running dashboards.

### 1) Install cloudflared (Ubuntu)
```bash
curl -fsSL https://pkg.cloudflare.com/cloudflare-main.gpg | sudo gpg --dearmor -o /usr/share/keyrings/cloudflare-main.gpg
echo "deb [signed-by=/usr/share/keyrings/cloudflare-main.gpg] https://pkg.cloudflare.com/cloudflared $(lsb_release -cs) main" | sudo tee /etc/apt/sources.list.d/cloudflared.list
sudo apt-get update
sudo apt-get install -y cloudflared
```

### 2) Authenticate and create tunnel
```bash
cloudflared tunnel login
cloudflared tunnel create hermes-dashboards
```

### 3) Create tunnel config
`/etc/cloudflared/config.yml`:
```yaml
tunnel: hermes-dashboards
credentials-file: /root/.cloudflared/<TUNNEL-UUID>.json

ingress:
  - hostname: dash3000.example.com
    service: http://100.71.71.17:3000
  - hostname: dash3001.example.com
    service: http://100.71.71.17:3001
  - service: http_status:404
```

### 4) Create DNS routes
```bash
cloudflared tunnel route dns hermes-dashboards dash3000.example.com
cloudflared tunnel route dns hermes-dashboards dash3001.example.com
```

### 5) Run as a service
```bash
sudo cloudflared service install
sudo systemctl enable cloudflared
sudo systemctl restart cloudflared
sudo systemctl status cloudflared --no-pager
```

### 6) Configure Cloudflare Access policies
For each app (`dash3000`, `dash3001`):
- Type: Self-hosted app.
- Domain: respective hostname.
- Policy (Allow): only trusted emails or IdP group.
- Session duration: short (e.g., 8h).
- Enable MFA/OTP checks.
- Deny by default.

### 7) Hardening extras
- Keep local firewall default-deny inbound for 3000/3001 from WAN.
- Keep SSH locked to existing safe path (no changes to control-plane exposure).
- Optionally protect app paths with service tokens for automation-only endpoints.

---

## Rollback plan (fast)
1. In Cloudflare Access: disable the app policy or set deny-all.
2. Stop connector:
```bash
sudo systemctl stop cloudflared
```
3. Remove DNS routes if needed:
```bash
cloudflared tunnel route dns delete dash3000.example.com
cloudflared tunnel route dns delete dash3001.example.com
```
4. Validate external hostnames no longer serve dashboards.

Rollback impact: external access removed; local/internal dashboard access remains unchanged.

---

## Dry-run verification checklist (trusted external user)
1. User not on allowlist visits `https://dash3000.example.com` → blocked by Access.
2. Allowed user visits `https://dash3000.example.com` → Access login prompt then dashboard loads.
3. Repeat for `https://dash3001.example.com`.
4. Confirm no direct public access to host IP ports from internet scan.
5. Confirm SSH access path remains exactly as before (no new inbound SSH rules).
6. Review Cloudflare Access logs for successful and denied events.
7. Restart `cloudflared` and verify routes recover automatically.

---

## Operational runbook notes
- User onboarding: add email/group in Access allow policy.
- User offboarding: remove from policy/IdP group (instant revoke after session expiry/forced revoke).
- Incident response: set deny-all in Access, then investigate logs.
- Change safety: test in one hostname first (`dash3000`) before enabling both.
