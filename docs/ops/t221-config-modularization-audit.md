# T221 — Config modularization with `$include`: current-state audit

Date (UTC): 2026-02-18

## Current state (observed)

- Runtime config is a **single monolithic file**: `~/.openclaw/openclaw.json`.
- No explicit `$include` key is currently present in active config.
- The file mixes:
  - durable policy/config (agents, channels, browser profiles),
  - environment-sensitive secrets (`botToken`, gateway token, provider API keys),
  - host-local values (ports, paths).

## Why this matters

Monolithic config increases operational risk:
1. Harder review/diff hygiene (policy + secrets + host state in one diff).
2. More snowflake edits via direct file changes.
3. Weak portability across environments (dev/stage/prod) without manual edits.

## Proposed modular target layout

```text
config/
  base.json                # shared non-secret defaults
  env/
    prod.json              # prod-specific overrides (non-secret)
    dev.json
  secrets.example.json     # shape only; no real values
```

And a root entrypoint pattern:

```json
{
  "$include": [
    "config/base.json",
    "config/env/prod.json"
  ]
}
```

## Validation checkpoint needed in next step

Before implementation, verify parser/runtime support for:
- `$include` (single string vs array),
- include path resolution (relative to cwd or current file),
- merge semantics (deep merge and override precedence),
- env interpolation support (`${ENV_VAR}`) and failure mode when missing.

## Immediate recommendation

Keep T221 in-progress and perform a controlled capability test (minimal include fixture + `openclaw` config validation path) before editing production config.
