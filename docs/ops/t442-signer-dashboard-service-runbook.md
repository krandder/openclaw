# T442 — SnapshotLink signer dashboard service runbook

## Service unit

- Source unit file: `systemd/snapshot-link-signer-dashboard.service`
- Listen port: `3002`
- App entry: `apps/snapshot-link-signer-dashboard/server.js`

## Install/update

```bash
sudo cp /home/ubuntu/.openclaw/workspace/systemd/snapshot-link-signer-dashboard.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now snapshot-link-signer-dashboard.service
```

## Verify

```bash
systemctl status snapshot-link-signer-dashboard.service --no-pager
curl -sS http://127.0.0.1:3002/health
curl -sS http://127.0.0.1:3002/api/ops
curl -sS http://127.0.0.1:3002/api/ops/history?limit=5
```

## Rollback/stop

```bash
sudo systemctl disable --now snapshot-link-signer-dashboard.service
sudo rm -f /etc/systemd/system/snapshot-link-signer-dashboard.service
sudo systemctl daemon-reload
```
