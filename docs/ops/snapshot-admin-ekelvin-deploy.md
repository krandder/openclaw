# SnapshotLinkRegistry Admin Panel — ekelvin.com deployment runbook

## Goal
Publish the admin panel at a dedicated public path:
- `https://ekelvin.com/snapshot-link-registry-admin`

Current local route in the task dashboard server:
- `/snapshot-link-registry-admin`
- `/snapshot-admin` (legacy alias)

The panel is already served from the task-dashboard process at:
- `http://100.71.71.17:3000/snapshot-link-registry-admin`

## Current observed prerequisite state
- `ekelvin.com` currently does not resolve from this environment yet.
- Edge host `https://dash3000.ekelvin.com/snapshot-link-registry-admin` resolves, but is behind Cloudflare Access login.

## Reverse-proxy mapping (required for final acceptance)
Map the public path to the local task-dashboard service host/port.

- Preserve HTTPS on `ekelvin.com`.
- Route path `/snapshot-link-registry-admin` to `127.0.0.1:3000` origin.
- Keep JS/CSS same-origin so wallet connect and RPC links continue working.

## Verification checklist
1. Local service route returns page HTML
   - title: `SnapshotLinkRegistry Admin Panel`
2. Wallet connect works with MetaMask / Rabby (manual browser test).
3. Role gate works:
   - owner can `setAdmin`
   - owner/admin can `upsert` and `removeBySnapshot`
4. Transaction links use `gnosisscan.io`.
5. Public URL loads panel directly (no Cloudflare Access login redirect):
   - `https://ekelvin.com/snapshot-link-registry-admin`

## Smoke commands
```bash
# local route
curl -sS http://100.71.71.17:3000/snapshot-link-registry-admin | head -n 20

# fallback public path currently in edge routing
curl -sS "https://dash3000.ekelvin.com/snapshot-link-registry-admin" | head -n 20
```

## Rollback
If production routing fails, remove/disable only the path mapping and keep local route unchanged.
