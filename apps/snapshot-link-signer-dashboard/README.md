# SnapshotLink Signer Dashboard (T442 scaffold)

Lightweight Node HTTP service intended for port `3002`.

## Endpoints

- `GET /health` — liveness
- `GET /api/ops` — reads pending link operations from `data/snapshot_link_ops.json`
- `GET /` — placeholder UI

## Run

```bash
PORT=3002 node apps/snapshot-link-signer-dashboard/server.js
```

Queue file format can be either:

```json
[{"id":"op-1","status":"pending"}]
```

or

```json
{"items":[{"id":"op-1","status":"ready_to_sign"}]}
```
