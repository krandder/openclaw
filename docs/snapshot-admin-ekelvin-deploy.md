# SnapshotLinkRegistry Admin Panel — ekelvin.com deployment runbook

## Goal
Publish the existing admin panel at a dedicated public URL:
- `https://ekelvin.com/snapshot-link-registry-admin`

Current local route (already implemented in task dashboard server):
- `/snapshot-link-registry-admin`
- `/snapshot-admin` (legacy alias)

## Reverse-proxy mapping (required)
Map the public path to the local task-dashboard service host/port.

Example upstream target:
- `http://127.0.0.1:3000/snapshot-link-registry-admin`

Required behavior:
1. Preserve HTTPS on `ekelvin.com`.
2. Path-route `snapshot-link-registry-admin` to task-dashboard upstream.
3. Keep JS/CSS fetches same-origin.

## Verification checklist
1. Public URL loads HTML title:
   - `SnapshotLinkRegistry Admin Panel`
2. Wallet connect works (MetaMask/Rabby).
3. Chain switch to Gnosis (100) works.
4. Role gate works:
   - owner can `setAdmin`
   - owner/admin can `upsert` and `removeBySnapshot`
5. Tx hash appears with `gnosisscan` link and confirms.

## Smoke commands
```bash
# local route
curl -sS http://127.0.0.1:3000/snapshot-link-registry-admin | head -n 20

# public route (after proxy cutover)
curl -sS https://ekelvin.com/snapshot-link-registry-admin | head -n 20
```

## Rollback
If production routing fails, remove/disable only the path mapping and keep local route unchanged.
