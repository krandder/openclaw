# Model misconfig recovery (runbook)

This instance uses OpenClaw with a pinned default model and deterministic guardrails to prevent cron stalls when a provider/model becomes unavailable.

## Symptoms (what this fixes)

- Cron jobs start timing out / failing immediately with messages like:
  - `Unknown model ...`
  - `Missing provider auth ...`
  - `fallbacks point to a provider with no profiles`
- `openclaw cron runs` shows repeated failures across otherwise unrelated jobs.

## Ground truth / policy

- Preferred provider: **openai-codex**
- Preferred default model: **openai-codex/gpt-5.3-codex**
- Instance repair script: `scripts/models_guard.py`
  - Quiet by default (`NO_REPLY` when nothing to do)
  - Can apply safe repairs with `--apply`
  - Fail-open policy: if fallbacks reference missing providers, clear fallbacks rather than failing closed.

## Quick diagnosis

```bash
openclaw models status --json | jq
```

Look for:

- `resolvedDefault` and `defaultModel`
- `auth.missingProvidersInUse`
- `fallbacks` (non-empty + missing providers is a common cause of cron stalls)

## Deterministic repair (recommended)

Dry-run (prints what it *would* change):

```bash
python3 /home/ubuntu/.openclaw/workspace/scripts/models_guard.py
```

Apply repairs:

```bash
python3 /home/ubuntu/.openclaw/workspace/scripts/models_guard.py --apply
```

Quiet health-check mode (good for cron/systemd timers):

```bash
python3 /home/ubuntu/.openclaw/workspace/scripts/models_guard.py --quiet
```

Expected outputs:

- `NO_REPLY` / `OK` → no changes needed
- `WOULD_REPAIR ...` → misconfig detected (dry-run)
- `REPAIRED ...` → changes applied

## Verify the fix

1) Confirm model status resolves to the preferred default:

```bash
openclaw models status --json | jq -r '.resolvedDefault, .defaultModel'
```

2) Spot-check recent cron runs (pick the failing job id):

```bash
openclaw cron runs <jobId> --limit 10
```

3) If jobs were failing due to model/provider issues, you should see subsequent runs succeed (or at least fail for their *real* underlying reason).

## If it keeps happening

- Check whether provider auth profiles disappeared (token revoked/expired):
  - `openclaw models status --json` → `auth.providers[].profiles.count`
- Reduce complexity: clear fallbacks explicitly:

```bash
openclaw models fallbacks clear
```

- If this is flapping daily/weekly, add a deterministic scheduled guard (systemd timer or cron) that runs:

```bash
python3 /home/ubuntu/.openclaw/workspace/scripts/models_guard.py --apply --quiet
```

## Notes on cron “pinned models”

Some cron payloads may set an explicit model override (to avoid drift). If a job is pinned to a model that no longer exists, it will fail even if the default model is healthy.

To audit:

```bash
openclaw cron list --json | jq
```

Search for `model` fields in job payloads and ensure they reference valid, installed provider/model strings.
