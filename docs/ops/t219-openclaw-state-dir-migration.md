# T219 — OPENCLAW_STATE_DIR migration plan (host: Hermes AWS)

## Goal
Move mutable OpenClaw runtime state out of the workspace tree into a dedicated state directory, while keeping config/code in workspace.

Target state dir:
- `/var/lib/openclaw`

## Current mutable-state inventory (2026-02-18)
Observed under workspace:
- `/home/ubuntu/.openclaw/workspace/data`
- `/home/ubuntu/.openclaw/workspace/logs`
- `/home/ubuntu/.openclaw/workspace/.taskmaster`

## Proposed split
Configuration / code (keep in workspace):
- `/home/ubuntu/.openclaw/workspace/**` docs, scripts, skills, static config templates

Mutable runtime state (move to state dir):
- `/var/lib/openclaw/data`
- `/var/lib/openclaw/logs`
- `/var/lib/openclaw/taskmaster`

## Migration guardrails
1. Create destination dirs with strict ownership (`ubuntu:ubuntu`) and mode `750`.
2. Stop gateway (or enter maintenance window) before final rsync cutover.
3. Copy data with `rsync -a --delete` and keep a timestamped backup snapshot.
4. Repoint runtime via environment/config (`OPENCLAW_STATE_DIR=/var/lib/openclaw`).
5. Restart gateway and run smoke checks (`openclaw status`, cron list, dashboard load).
6. Keep rollback pointer to previous workspace paths for one verification window.

## Rollback
If any smoke check fails:
- restore old env/config value;
- restart gateway;
- use workspace-local state paths until issue is fixed.

## Next implementation steps
- Confirm exact OpenClaw config keys/env vars consumed for state/log/data path resolution on this host.
- Add idempotent migration script (`scripts/migrate_openclaw_state_dir.sh`) with dry-run and rollback notes.
- Execute migration in controlled window and capture evidence in TASK_LOG.
