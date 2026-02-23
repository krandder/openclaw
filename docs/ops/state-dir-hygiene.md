# State directory hygiene (`OPENCLAW_STATE_DIR`) vs git repo

## Purpose
Keep persistent runtime state out of the git repo while keeping reproducible configuration and docs in the repo.

## Rule of thumb
- **If the file is generated at runtime, host-specific, secret-bearing, high-churn, or large → keep in `OPENCLAW_STATE_DIR`.**
- **If the file is intentional source-of-truth config, scripts, docs, or versioned policy → keep in repo.**

## What belongs in `OPENCLAW_STATE_DIR`

### Runtime/session artifacts
- Session databases and transcripts
- Queue/backlog state used by gateway runtime
- Lock files, PID files, temporary runtime journals

### Caches (rebuildable)
- Browser/session cache
- Embedding/search cache
- API response caches and dedup keys

### Credentials/secrets (host-local only)
- OAuth/session tokens
- Provider refresh tokens
- Any derived auth material written during login flows

### Volatile telemetry
- Rolling counters/health snapshots
- Last-seen timestamps and heartbeat files
- Crash dumps or transient debug traces

## What belongs in repo (versioned)
- `docs/` runbooks, architecture notes, operational policy
- `scripts/` deterministic helpers
- `skills/` and reusable prompt/runtime behavior
- Task/workflow source of truth (Taskmaster JSON, 5WHY, decision log) per single-writer policy
- Checked-in config templates and non-secret defaults

## Never commit from state dir
- Add a standing guard: ignore state directory paths in `.gitignore` and avoid symlinking state files into tracked locations.
- If a file in state is needed for debugging, export a **sanitized** snapshot into `docs/` or `artifacts/` with secrets removed.

## Cleanup and rotation policy

### Daily (light)
- Remove stale temp files and expired lock files
- Trim transient debug logs older than 7 days

### Weekly (standard)
- Purge rebuildable caches older than 14 days
- Rotate large runtime logs; keep recent window only

### Monthly (deep)
- Review top disk consumers in state dir
- Purge orphaned sessions/caches no longer referenced
- Verify secret file permissions remain `0600`

## Suggested automation checks
- Disk budget alarm for state dir size growth
- Secret-permission check (`0600`) on token files
- Cache TTL sweep job with conservative defaults
- Optional “dry-run cleanup” mode before destructive pruning

## Recovery posture
- Treat state dir as **recoverable runtime data** unless explicitly backed up.
- Back up only what is truly needed for continuity (e.g., selected session metadata), never broad raw caches by default.
- Keep restore playbook documented separately from runtime cleanup.

## Quick operator checklist
1. Is this file generated/host-specific/secret? → put in state dir.
2. Is this file policy/config/source meant for review/versioning? → put in repo.
3. Before cleanup, run dry-run and confirm no active process depends on targets.
4. Never move secrets into repo for convenience.
