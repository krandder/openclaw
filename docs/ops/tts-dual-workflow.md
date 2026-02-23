# TTS Dual Workflow Standardization (T138)

## Goal
Use a predictable two-lane TTS policy:
- **Lane A (fast/local):** low-latency speech for quick confirmations and iterative interactions.
- **Lane B (high-quality/server):** clearer voice for final user-facing audio, longer summaries, or important updates.

## Decision rules
1. **Use fast/local** when speed matters more than fidelity:
   - short acknowledgements
   - rapid back-and-forth
   - testing/dry-runs
2. **Use high-quality/server** when clarity and tone matter:
   - user-requested audio answers
   - long-form explanations
   - externally shared voice notes
3. If unclear, default to **fast/local first**, then regenerate in **high-quality/server** when requested.

## Content-length guidance
- <= 240 chars: fast/local preferred
- 240-900 chars: either lane depending on urgency
- > 900 chars: high-quality/server preferred

## Operational guardrails
- Keep one message per audio file (avoid merged multi-topic clips).
- For sensitive/external contexts, review text before audio generation.
- Preserve original text in logs when needed for traceability.

## Tool preference mapping
- `tts` tool remains the canonical synthesis interface.
- Preference is selected by intent:
  - quick internal/iterative -> fast/local
  - polished user delivery -> high-quality/server
- Channel formatting remains unchanged (`MEDIA: <path>` output consumed by OpenClaw transport).

## Voice baseline
- Default style target: warm, clear, neutral pace.
- Environment note updated in `TOOLS.md` under TTS preferences.
