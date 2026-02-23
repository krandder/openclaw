# Entity Registry (Canonical IDs)

Purpose: reduce name ambiguity across summaries/digests by mapping aliases to stable IDs.

## Canonical IDs (v1)
- `person.kelvin` → aliases: Kas, Kelvin, @azsantosk
- `person.jose_benfati` → aliases: Jose, Benfati
- `agent.hermes` → aliases: Hermes, @azhermes_bot
- `agent.kasclaudebot` → aliases: @kasclaudebot
- `project.futarchy_labs` → aliases: FAO, futarchy-fi

## Usage rules
1. In summaries, first mention as `Display Name (entityId)`.
2. On later mentions, use short display name only.
3. When aliases collide, prefer canonical `entityId` in evidence lines.
4. Update `memory/ENTITY_REGISTRY.json` before adding new entities to avoid drift.

## Next integration step
Wire digest/progress scripts to normalize known aliases via this registry before rendering text.
