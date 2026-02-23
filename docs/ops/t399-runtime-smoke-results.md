# T399 — Runtime smoke tests for difficulty aliases

Timestamp (UTC): 2026-02-18T07:08Z
Session: `agent:main:cron:a79546d4-b303-4bf5-938b-b972a6b2ebeb`

## Test method
Used `session_status` model override with a deterministic probe of each difficulty alias and provider-qualified variant.

## Result matrix

| Model override | Result |
|---|---|
| `difficulty-high` | `Model "anthropic/difficulty-high" is not allowed.` |
| `difficulty-medium` | `Model "anthropic/difficulty-medium" is not allowed.` |
| `difficulty-low` | `Model "anthropic/difficulty-low" is not allowed.` |
| `difficulty-trivial` | `Model "anthropic/difficulty-trivial" is not allowed.` |
| `openai-codex/difficulty-high` | `Model "openai-codex/difficulty-high" is not allowed.` |
| `anthropic/difficulty-medium` | `Model "anthropic/difficulty-medium" is not allowed.` |
| `cerebras/difficulty-low` | `Model "cerebras/difficulty-low" is not allowed.` |
| `openai-codex/difficulty-trivial` | `Model "openai-codex/difficulty-trivial" is not allowed.` |
| `openai-codex/gpt-5.3-codex` (control) | Success (`session_status` returned runtime card) |

## Summary
Runtime confirms difficulty aliases are not currently resolvable/allowed in live model policy, while direct canonical model id works. This reproduces the runtime alias gap and provides deterministic smoke evidence for downstream fallback/deployment tasks.
