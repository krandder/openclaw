# Housekeeping: disk + workspace cleanup

Task T187 implementation.

## Script
- Path: `scripts/housekeeping_instance.sh`
- Purpose:
  - prune `workspace/tmp_logs` files older than N days
  - remove stale `logs*.tgz` artifacts in workspace root
  - optional cache cleanup (`--clean-caches`)
  - report before/after size and reclaimed estimate
  - optional size budget gate (`--size-budget-mb`)

## Usage
Dry run (safe preview):

```bash
scripts/housekeeping_instance.sh --dry-run --tmp-logs-days 7
```

Live run:

```bash
scripts/housekeeping_instance.sh --live --tmp-logs-days 7
```

## Systemd schedule (daily)
Template units are in `systemd/`:
- `housekeeping-instance.service`
- `housekeeping-instance.timer`

Install (user-level):

```bash
mkdir -p ~/.config/systemd/user
cp systemd/housekeeping-instance.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now housekeeping-instance.timer
systemctl --user list-timers | grep housekeeping-instance
```
