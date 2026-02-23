# Model aliasing and routing policy (T128)

Goal: keep human facing model names stable (codex, codex-cheap, etc) while ensuring
OpenClaw can always resolve the configured default model for cron jobs.

Important (incident 2026-02-15): in OpenClaw 2026.2.9, setting
`agents.defaults.model.primary` to a providerless string (for example `codex`)
without a matching `openclaw models aliases` entry can be mis-resolved
(we observed a fallback to `anthropic/codex`) and can stall cron jobs.

## Recommended approach (this instance)

1) Set the default model to a fully qualified provider/model id:

```bash
openclaw models set openai-codex/gpt-5.3-codex
openclaw models fallbacks clear
```

2) Optional: create friendly aliases (alias -> model id) so configs and cron job
payloads can use stable short names:

```bash
openclaw models aliases add codex openai-codex/gpt-5.3-codex
openclaw models aliases add codex-cheap openai-codex/gpt-5.1-mini
openclaw models aliases add codex-reasoning openai-codex/gpt-5.3-codex

# Then you may set by alias instead of full id:
openclaw models set codex
```

3) Only add Anthropic fallbacks if Anthropic auth exists.

Check:

```bash
openclaw models status --json | jq -r '.auth.missingProvidersInUse'
```

If that includes `"anthropic"`, do not add Anthropic fallbacks.

## Routing policy

- Default interactive work: `codex` (quality baseline)
- Background jobs and subagents: `codex-cheap` (cost first)
- Complex reasoning / incident response: `codex-reasoning` temporarily

## Difficulty alias operator guide (T374/T402)

Use these aliases when selecting a model lane manually (session override, agent lane, or cron policy):

| Alias | Typical use | Quality | Speed/latency | Relative cost |
|---|---|---|---|---|
| `difficulty-trivial` | Heartbeats, short status checks, deterministic transforms | Low | Fastest | Lowest |
| `difficulty-low` | Routine triage, lightweight summaries, low-risk ops | Low-medium | Very fast | Low |
| `difficulty-medium` | Default for most user-facing turns and normal task work | Medium-high | Fast | Medium |
| `difficulty-high` | Hard debugging, incident analysis, design tradeoffs with ambiguity | High | Slower | High |
| `difficulty-very-high` | Rare escalation only: high-stakes reasoning where quality dominates | Highest | Slowest | Highest |

Quick selection rules:
- Start at `difficulty-medium` for normal work.
- Drop to `difficulty-low` (or `difficulty-trivial`) if throughput/cost is the priority and task risk is low.
- Escalate to `difficulty-high` only when medium fails to produce reliable output.
- Use `difficulty-very-high` sparingly and time-box it; always de-escalate after the hard step is done.

## Guardrails

- After any model change, run:

```bash
openclaw models status --plain
openclaw models status --json | jq -r '.auth.missingProvidersInUse'
```

- The 5-minute ops heartbeat includes a `models:` line and will surface missing
providers and recent cron `lastError` values.
- A deterministic repair tool exists:

```bash
python3 /home/ubuntu/.openclaw/workspace/scripts/models_guard.py --apply --quiet
```
