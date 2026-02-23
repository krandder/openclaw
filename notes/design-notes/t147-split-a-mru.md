# T147 Split A — Minimal reproducible unit (MRU)

Goal: isolate the timeout-prone units into direct script invocations and verify runtime budget independent of cron/LLM overhead.

## Commands

```bash
/usr/bin/time -f 'elapsed=%E maxrss=%MKB' python3 scripts/progress_ping_delta.py >/tmp/progress_ping_delta.out
/usr/bin/time -f 'elapsed=%E maxrss=%MKB' python3 scripts/host_safety_probe.py >/tmp/host_safety_probe.out
```

## Observed output (2026-02-17 UTC)

- `progress_ping_delta.py`: `elapsed=0:00.23 maxrss=19676KB`
- `host_safety_probe.py`: `elapsed=0:00.12 maxrss=29720KB`

Functional output snapshot:
- `progress_ping_delta.py` emitted context-guard suppression notice (non-error deterministic output).
- `host_safety_probe.py` emitted `NO_REPLY`.

## Acceptance for split A

- [x] Minimal reproducible unit isolated to the two scripts.
- [x] Deterministic validation commands recorded.
- [x] Runtime comfortably below 10s target for both units.
- [x] Evidence saved for split B integration/verification.
