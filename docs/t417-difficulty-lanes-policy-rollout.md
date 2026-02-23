# T417 — Difficulty lanes policy rollout

## Policy applied (Kas)

- **default lane**: `difficulty-medium`
- **fast fallback**: `cerebras/difficulty-low`
- **quality escalation (sometimes)**: `difficulty-high`
- **rare escalation**: `difficulty-very-high`
- **minimal-cost floor**: `difficulty-trivial`

Interpretation: normal traffic should stay on medium/low for speed/cost; high is available for harder prompts; very-high is reserved for exceptional cases.

## Config changes

Updated `openclaw-config/base.json5`:

1. Added alias:
   - `difficulty-very-high -> openai-codex/gpt-5.3-codex`
2. Changed `agents.defaults.model`:
   - primary: `difficulty-medium`
   - fallbacks: `cerebras/difficulty-low`, `difficulty-high`, `difficulty-trivial`, `difficulty-very-high`
3. Changed agent lanes:
   - `researcher`: medium -> low -> high -> very-high
   - `coder`: medium -> low -> high -> very-high
   - `ops`: low -> trivial -> medium -> high

## Validation steps

```bash
python3 /home/ubuntu/.openclaw/workspace/openclaw-config/scripts/compose_openclaw_config.py \
  --base /home/ubuntu/.openclaw/workspace/openclaw-config/base.json5 \
  --env /home/ubuntu/.openclaw/workspace/openclaw-config/env/prod.json5 \
  --out /home/ubuntu/.openclaw/workspace/openclaw-config/openclaw.json5 \
  --check

# optional runtime sanity (may report missing env vars until deployment env is complete)
openclaw status
```

## Notes

This task updates composed config + policy docs only. Live runtime adoption depends on deploy/apply of composed config and gateway restart under preflight guardrails from T416.
