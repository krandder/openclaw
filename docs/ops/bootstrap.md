# Fresh AWS Bootstrap (OpenClaw Worker Host)

This runbook provisions a new Ubuntu host into an OpenClaw-capable worker box with sane defaults and no inline secrets.

## Scope

Bootstraps:
- Base packages (git/jq/python/build tools)
- Node.js 22 + npm
- Global `openclaw` install
- Workspace skeleton under `~/.openclaw/workspace`
- Optional Tailscale package install

Does **not** bootstrap secrets, identity tokens, or chat credentials.

## Prerequisites

- Ubuntu 22.04+ host
- sudo/root access
- Network egress for apt/npm

## Scripts

- Provisioner: `scripts/bootstrap_instance.sh` (idempotent; safe to re-run)
- Validator: `scripts/bootstrap_validate.sh` (post-bootstrap hard checks)

## Usage

```bash
cd /home/ubuntu/.openclaw/workspace
sudo bash scripts/bootstrap_instance.sh
```

Optional environment overrides:

```bash
sudo OPENCLAW_USER=ubuntu NODE_MAJOR=22 ENABLE_TAILSCALE=1 \
  bash scripts/bootstrap_instance.sh
```

## Post-bootstrap manual steps

1. Switch to target user and authenticate OpenClaw:
   ```bash
   sudo -iu ubuntu
   openclaw login
   ```
2. Configure `~/.openclaw/openclaw.json` for channels, cron jobs, and model policy.
3. Place secrets in environment files (for example `/etc/openclaw/openclaw.env`) and reference them from systemd units.
4. Run setup to install systemd units, crontab, and validate:
   ```bash
   cd /home/ubuntu/.openclaw/workspace
   bash infra/host/setup.sh
   ```
5. Run validation checklist:
   ```bash
   sudo OPENCLAW_USER=ubuntu bash /home/ubuntu/.openclaw/workspace/scripts/bootstrap_validate.sh
   ```
6. Validate runtime:
   ```bash
   openclaw status
   openclaw gateway status
   ```
7. If using Tailscale:
   ```bash
   sudo tailscale up
   ```

## Notes

- Keep config in versioned files where possible; avoid ad-hoc manual drift.
- Never embed API tokens in scripts or committed unit files.
- Systemd units live in `infra/host/systemd/`, system crontab in `infra/host/crontab` — both installed by `setup.sh`.
- Never edit crontab directly on the host (`crontab -e`). A drift detector runs daily and reports mismatches.
