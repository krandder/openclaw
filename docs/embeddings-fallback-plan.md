# Embeddings fallback plan (T130)

## Goal
Make `memory_search`/semantic retrieval resilient when the primary embeddings provider is unavailable, rate-limited, slow, or returns degraded quality.

**Constraints:**
- Keep the existing user-facing behavior (fast, low-noise; don’t spam retries).
- Prefer deterministic fallbacks before escalating to LLM-heavy workflows.
- Don’t silently change long-term memory content; this is only about retrieval.

## When to fall back
Trigger fallback when any of the following is true:
1. **Provider hard failure**: network error / 5xx / auth error.
2. **Rate limit**: 429 / quota exhaustion.
3. **Latency SLO breach**: embedding call exceeds a threshold (e.g. >2s p95) or times out.
4. **Quality degradation heuristics** (optional): retrieval returns <K hits above minScore across multiple queries in a short window.

## Fallback chain (recommended)
1. **Primary (cloud, high quality):** Voyage (or current configured provider).
2. **Secondary (cloud, widely available):** OpenAI text-embedding-3-small (cheap) or -large (quality) depending on budget.
3. **Tertiary (local, always-on):**
   - `nomic-embed-text-v1.5` via `llama.cpp`/Ollama (if installed), or
   - `sentence-transformers/all-MiniLM-L6-v2` via Python (fast CPU baseline).
4. **Last resort (no embeddings):** lexical search:
   - ripgrep / trigram-like scoring over MEMORY.md + memory/*.md + optional session logs.

This ordering optimizes for: quality → availability → determinism.

## Implementation sketch (minimal-invasive)
Add a thin “embedder router” in the retrieval pipeline:

### Interface
- `embed(texts: list[str]) -> list[vector]`
- `healthcheck() -> ok|degraded|down` (cached)

### Router logic
- Try primary.
- On fallback-trigger condition, record an in-memory (and optionally file) counter and immediately try next provider.
- Stop after first success.
- If all providers fail, switch to lexical search.

### State / telemetry
Persist small health state to `data/embeddings-health.json`:
- `primaryConsecutiveErrors`
- `lastPrimaryErrorAtMs`
- `currentProvider`
- `lastFallbackReason`

Use this for:
- throttling repeated failures (cooldown window)
- dashboard visibility later (optional)

## Where to integrate
- **Memory tools path**: `functions.memory_search` implementation (or the service behind it) should call the router.
- If tool-level integration isn’t accessible, implement it in the higher-level “memory pipeline” wrapper that prepares the query and dispatches to memory_search.

## Acceptance criteria
- If primary is down, retrieval still returns results using secondary/tertiary without user intervention.
- No additional message noise.
- Fallback decision is observable in logs/telemetry (for debugging).
- Worst-case: lexical search still returns *something* quickly.

## Next steps
1. Inspect current embeddings provider wiring (config + code path) to confirm what’s primary today.
2. Pick the concrete secondary provider (OpenAI vs other) based on existing credentials.
3. Decide local option (Ollama vs sentence-transformers) based on what’s installed on this host.
4. Implement router + small telemetry file.
