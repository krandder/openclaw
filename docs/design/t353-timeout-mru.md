# T353 MRU — cron timeout isolation (stabilization split A)

## Goal
Produce a minimal, deterministic reproduction unit for the timeout-prone stabilization path without running full cron fanout.

## Scope (smallest verifiable slice)
Measure only the two core scripts involved in prior timeout reports:
1. `scripts/progress_ping_delta.py`
2. `scripts/host_safety_probe.py`

## Validation command
```bash
python3 - <<'PY'
import subprocess,time
cmds=[
 ('progress_ping_delta','python3 /home/ubuntu/.openclaw/workspace/scripts/progress_ping_delta.py --max-lines 5'),
 ('host_safety_probe','python3 /home/ubuntu/.openclaw/workspace/scripts/host_safety_probe.py'),
 ('safe_mode_guard','python3 /home/ubuntu/.openclaw/workspace/scripts/safe_mode_guard.py')
]
for name,cmd in cmds:
    t0=time.time();
    p=subprocess.run(cmd,shell=True,capture_output=True,text=True)
    dt=time.time()-t0
    out=(p.stdout.strip().splitlines() or [''])[0][:160]
    print(f"{name}\t{dt:.3f}s\trc={p.returncode}\t{out}")
PY
```

## Observed output (2026-02-17 UTC)
- `progress_ping_delta` = `0.324s`, `rc=0`
- `host_safety_probe` = `0.178s`, `rc=0`
- `safe_mode_guard` = `0.069s`, `rc=0`

## Acceptance for split A
- Repro unit is deterministic and single-command runnable.
- Runtime evidence captured with return codes and first-line outputs.
- Unit is narrow enough to be reused by split-B integration verification.
