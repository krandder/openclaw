# T581 — DNS + Cloudflare Tunnel Routing Runbook (Public Mode)

Generated: 2026-02-26 UTC  
Task: T581 (BAYES-44)

## Objective

Expose `bayes.futarchy.ai` publicly via Cloudflare Tunnel in **public mode** (no Cloudflare Access login), routing to the Bayes service running on this host.

Target endpoint:
- `https://bayes.futarchy.ai/healthz` → `200` and Bayes JSON payload.

---

## Topology (public mode)

- Public hostname: `bayes.futarchy.ai`
- Cloudflare Tunnel ingress target: `http://127.0.0.1:3200`
- Local service: `bayes-market.service` (user systemd)
- Probe script: `scripts/bayes_public_route_probe.sh`

Flow:

`Internet -> Cloudflare DNS -> Cloudflare Tunnel -> 127.0.0.1:3200 -> bayes-market`

---

## Prerequisites

1. Bayes service is installed and healthy locally:
   - `curl -sS http://127.0.0.1:3200/healthz`
2. Tunnel service is running on host (token mode or named tunnel mode).
3. You have Cloudflare DNS and Zero Trust/Tunnel permissions for `futarchy.ai` zone.

---

## Step 1 — Ensure local service is healthy

```bash
systemctl --user status bayes-market.service --no-pager
curl -sS http://127.0.0.1:3200/healthz
```

Pass condition:
- JSON response contains `"service": "bayes-market"` and status `ok`.

---

## Step 2 — Add tunnel hostname route

In Cloudflare Zero Trust (Tunnels):

1. Open the active tunnel used by this host.
2. Add public hostname:
   - **Hostname:** `bayes.futarchy.ai`
   - **Service:** `http://127.0.0.1:3200`
3. Save/deploy tunnel config.

If using managed tunnel config YAML, equivalent ingress intent is:

```yaml
ingress:
  - hostname: bayes.futarchy.ai
    service: http://127.0.0.1:3200
  - service: http_status:404
```

---

## Step 3 — DNS verification

Ensure DNS record exists for `bayes.futarchy.ai` and is active through Cloudflare proxy.

Typical outcomes:
- tunnel-managed CNAME to `<tunnel-id>.cfargotunnel.com` (proxied), or
- equivalent route created automatically by Zero Trust UI.

Check:

```bash
getent hosts bayes.futarchy.ai || true
```

---

## Step 4 — Access policy (public mode)

In Cloudflare Access policies for this hostname/app:

- Set policy to **bypass/public** for `bayes.futarchy.ai`.
- Confirm no login challenge is applied to `/healthz`.

Requirement for BAYES MVP gate:
- Public health endpoint must not redirect to Access login.

---

## Step 5 — End-to-end validation

Run the deterministic probe:

```bash
bash /home/ubuntu/.openclaw/workspace/scripts/bayes_public_route_probe.sh
```

Expected success output includes:
- `HTTP=200`
- body head containing `"service": "bayes-market"`
- `PROBE_OK`

Optional manual checks:

```bash
curl -sSI https://bayes.futarchy.ai/healthz | head -n 10
curl -sS https://bayes.futarchy.ai/healthz | python3 -m json.tool
```

---

## Troubleshooting

## Case A: `PROBE_FAIL` + HTML login page
Cause: Access policy still enforced.
Fix: Set app/hostname policy to bypass/public for this endpoint.

## Case B: DNS resolves, but `HTTP=52x`
Cause: tunnel route exists, backend unavailable.
Fix:
- verify `bayes-market.service` status
- verify local `127.0.0.1:3200` health response
- verify tunnel ingress target and service port

## Case C: DNS does not resolve
Cause: route/record not created or wrong zone.
Fix:
- verify hostname created in the correct Cloudflare account/zone
- ensure record is active and proxied

## Case D: Intermittent 404 from tunnel
Cause: missing default ingress fallback or stale config.
Fix:
- check tunnel ingress ordering
- ensure hostname rule is above default `http_status:404`

---

## Rollback (public exposure off)

1. Remove/disable tunnel hostname route for `bayes.futarchy.ai`.
2. Optionally stop local service:

```bash
systemctl --user disable --now bayes-market.service
```

3. Confirm route no longer serves Bayes health payload.

---

## Evidence capture template (for launch gate)

```md
## T581 Routing Evidence (<date>)
- Tunnel route: bayes.futarchy.ai -> http://127.0.0.1:3200 (configured)
- Access policy: public/bypass (confirmed)
- Local health: PASS (`curl http://127.0.0.1:3200/healthz`)
- Public probe: PASS (`scripts/bayes_public_route_probe.sh` -> PROBE_OK)
- Notes/owners:
```

---

## Related references

- `docs/ops/bayes-market-deploy.md`
- `scripts/bayes_public_route_probe.sh`
- `infra/host/systemd/bayes-market.service`
