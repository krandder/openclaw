# T445 — Minimal Reproducible Unit (SnapshotLinkRegistry)

## Scope

Smallest deterministic unit for SnapshotLinkRegistry regression behavior replay.

## Validation command

```bash
cd /home/ubuntu/.openclaw/workspace/repos/futarchy-fi/futarchy-orchestrator
npx hardhat test test/SnapshotLinkRegistry.regression.smoke.test.js
```

## Result (UTC run)

- Suite: `SnapshotLinkRegistry — regression fixture smoke`
- Test: `replays representative fixture transitions deterministically`
- Outcome: `1 passing`
- Runtime: `~974ms`

This provides a minimal, reproducible acceptance slice for split-A isolation.
