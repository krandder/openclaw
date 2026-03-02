# Infrastructure Drift Reconciler

## Philosophy

Agents create infrastructure — systemd units, cron jobs, config files — outside
the repo, on the host machine. This infrastructure has no version control, no
audit trail, and no drift detection. When something is renamed, moved, or
replaced, the old version can linger undetected for weeks.

The drift reconciler fixes this with a simple contract:

1. **Declare** everything in `infra/infrastructure-manifest.yaml` — the single
   source of truth for what SHOULD exist on this machine.
2. **Detect** drift automatically every 30 minutes — the reconciler compares
   live state against the manifest and reports discrepancies as incidents.
3. **Don't enforce** — the reconciler never auto-fixes. It reports; humans
   decide remediation.

This is "infrastructure as code" at the lightest possible layer: a YAML file
that describes desired state, and a script that checks reality against it.

## Components

| File | Purpose |
|------|---------|
| `infra/infrastructure-manifest.yaml` | Declarative manifest of all host infrastructure |
| `scripts/infra_drift_reconciler.py` | Reconciler script (checks live state, reports drift) |
| `infra/host/systemd/infra-drift-reconciler.timer` | Runs reconciler every 30 min |
| `infra/host/systemd/infra-drift-reconciler.service` | Oneshot service unit |

## Manifest Structure

The manifest covers five categories:

- **`systemd_user_services`** — user-level services (`systemctl --user`)
- **`systemd_user_timers`** — user-level timers
- **`systemd_system_services`** — system-level services (`sudo systemctl`)
- **`cron_user`** — expected user crontab entries
- **`cron_root`** — root crontab (expected empty)

Each entry has an `expected` state:

- `enabled` — should be enabled and active
- `dead` — should not be running
- `static` — timer-triggered oneshot; just verify the unit file exists

## How Drift is Reported

Findings go through `scripts/incident.py` → `data/incidents/YYYY-MM-DD.jsonl`
→ `incident_ingest.py` → `incidents.db` → dashboard. Category: `config-error`,
source: `drift-reconciler`, tagged with `drift`.

Error-severity findings (e.g., a service that should be dead but is running)
also trigger Telegram notifications via the standard incident pipeline.

## Undeclared Service Detection

The reconciler also scans for user services matching watched patterns
(`openclaw-*`, `task*`, `colony-*`, `dashboard-*`, `*-bot*`) that are NOT in the
manifest. This catches rogue services created by agents that forgot to update
the manifest.

## Usage

```bash
# Dry run (no incidents written)
.venv/bin/python scripts/infra_drift_reconciler.py --dry-run

# Live run (writes incidents)
.venv/bin/python scripts/infra_drift_reconciler.py

# Check timer status
systemctl --user status infra-drift-reconciler.timer
```

## Updating the Manifest

When adding or removing infrastructure, update the manifest:

1. Edit `infra/infrastructure-manifest.yaml`
2. Run `scripts/infra_drift_reconciler.py --dry-run` to verify
3. Commit the change

The reconciler's own timer is declared in the manifest (self-referential check).
