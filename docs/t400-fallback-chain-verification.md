# T400 — Fallback chain verification per difficulty

Timestamp (UTC): 2026-02-18T07:11Z  
Session: `agent:main:cron:a79546d4-b303-4bf5-938b-b972a6b2ebeb`

## Goal
Force/observe fallback behavior and confirm safe degradation for each difficulty lane (`difficulty-high/medium/low/trivial`).

## Evidence gathered

1) Re-composed config snapshot:
- Command: `python3 openclaw-config/scripts/compose_openclaw_config.py --base base.json5 --env env/prod.json5 --out /tmp/openclaw.t400.compose.json5`
- Result: composed config includes all eight difficulty alias keys under `agents.defaults.models`.

2) Live runtime config snapshot comparison:
- Artifact: `/tmp/t400_fallback_probe.txt`
- Result: all eight difficulty alias keys are present in composed config, but **absent in live** `/home/ubuntu/.openclaw/openclaw.json`.

3) Runtime forced-alias probe results (from T399 smoke):
- `difficulty-high/medium/low/trivial` and provider-qualified alias variants all return `Model "..." is not allowed.`
- Control model (`openai-codex/gpt-5.3-codex`) succeeds.
- Source: `docs/t399-runtime-smoke-results.md`

## Verification outcome
- Expected fallback-chain behavior cannot be validated in live runtime because alias entries are not deployed to active config.
- Forced alias probes fail at allowlist/policy gate before any lane-level fallback/degradation path can execute.

## Pass/Fail
- **FAIL (blocked by runtime deployment gap)**

## Exact dependency required
Deploy composed difficulty-alias config to live gateway config path (`/home/ubuntu/.openclaw/openclaw.json`) and restart/apply, then rerun fallback verification matrix.
