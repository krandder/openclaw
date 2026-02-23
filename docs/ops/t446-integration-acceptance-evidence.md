# T446 — SnapshotLinkRegistry split-B integration acceptance evidence

## Deterministic verification command

```bash
cd /home/ubuntu/.openclaw/workspace/repos/futarchy-fi/futarchy-orchestrator
npx hardhat test \
  test/SnapshotLinkRegistry.auth.test.js \
  test/SnapshotLinkRegistry.behavior.test.js \
  test/SnapshotLinkRegistry.invariants.test.js \
  test/SnapshotLinkRegistry.regression.smoke.test.js
```

## Result

- Suites executed: auth/ownership, behavior, invariants, regression smoke
- Outcome: **8 passing**, 0 failing
- Runtime: ~2s

This integrates split-A minimal unit into a broader deterministic acceptance set for parent split flow.
