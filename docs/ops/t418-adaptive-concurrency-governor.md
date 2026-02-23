# T418 — Provider quota-aware adaptive concurrency governor

Implemented first-pass governor script:
- `scripts/adaptive_concurrency_governor.py`

## What it does

- Scans recent local evidence for quota/rate-limit pressure:
  - `TASK_LOG.md` tail (regex: `rate limit`, `429`, `quota`, `throttle`)
  - `data/task-dashboard/state.json` cron error fields
- Computes profile:
  - `normal` (higher concurrency)
  - `conservative` (reduced concurrency)
- Applies gradual recovery:
  - stays conservative until `recover_clean_windows` consecutive clean runs
- Writes state snapshot to:
  - `data/host-health/adaptive_concurrency_state.json` (when `--write-state` is used)

## Current default policy

- Trigger conservative when `totalSignals >= 2`
- Normal profile: `maxConcurrent=2`, `subagentsMaxConcurrent=2`
- Conservative profile: `maxConcurrent=1`, `subagentsMaxConcurrent=1`
- Recovery gate: 3 clean windows before returning to normal

## Command

```bash
python3 scripts/adaptive_concurrency_governor.py --write-state
```

Output is a single JSON recommendation payload including profile, reason, and evidence counters.

## Validation evidence (this run)

- Script executed successfully and wrote state file.
- Output indicated conservative profile due to recent rate-limit signatures in TASK_LOG tail:
  - `profile=conservative`
  - `recommended.maxConcurrent=1`
  - `recommended.subagentsMaxConcurrent=1`

## Next integration step

Wire this script into the operations control path (preflight/heartbeat or dedicated cron) so recommendations can be safely applied to composed config + restart flow under guardrails from T416.
