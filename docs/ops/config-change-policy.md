# Config change policy (Git-first, no snowflake edits)

## Policy

1. **Canonical source** is repo-managed config at:
   - `/home/ubuntu/.openclaw/workspace/openclaw-config/`
2. Do not hand-edit runtime config files on host (`~/.openclaw/openclaw.json` / ad-hoc paths) except emergency hotfixes.
3. Normal flow: edit config in Git -> validate -> apply/restart -> verify -> commit.

## Standard workflow

```bash
cd /home/ubuntu/.openclaw/workspace/openclaw-config
python3 scripts/compose_openclaw_config.py --check
python3 /home/ubuntu/.openclaw/workspace/scripts/config_drift_check.py --strict
```

If checks pass, apply via your normal OpenClaw restart/apply path and then verify:

```bash
openclaw status
```

## Drift check

Use:

```bash
python3 /home/ubuntu/.openclaw/workspace/scripts/config_drift_check.py
```

- `NO_REPLY` => no drift detected.
- `DRIFT_*` => runtime config path/content diverges from repo-managed config.

## Emergency hotfix workflow (allowed, then reconcile)

Use this only for incident mitigation.

1. Apply minimal emergency fix.
2. Immediately open a follow-up task to backport the exact change to `openclaw-config`.
3. Re-compose and run `config_drift_check.py --strict`.
4. Do not close incident until drift returns to clean (`NO_REPLY`).

## Definition of done

- Runtime points to canonical path (or byte-equivalent composed config).
- Drift check returns `NO_REPLY`.
- Changes are committed in repo-managed config.
