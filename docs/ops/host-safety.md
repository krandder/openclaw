# Host Safety Guardrails

Goal: keep the AWS host healthy enough that cron workers and the gateway remain reliable.

This instance implements a deterministic host safety probe that runs from cron. It maintains a host-wide `safeMode` flag other jobs can consult to throttle/skip heavy work.

## Components

- Probe script: `scripts/host_safety_probe.py`
- Probe state (last level/message): `data/host_safety_state.json`
- Host-wide safe-mode flag: `data/safe_mode.json`
- Safe-mode gate/wrapper: `scripts/safe_mode_guard.py`

## Safe Mode Semantics

`data/safe_mode.json` is written on every probe run.

- `safeMode=false` when level is `CLEAR`
- `safeMode=true` when level is `WARN` or `CRITICAL`

Jobs that do potentially heavy work should check safe-mode first and skip if `safeMode=true`.

## Thresholds (Current)

The probe classifies host status with these default triggers:

- Memory available:
  - WARN if `< 20%`
  - CRITICAL if `< 12%`
- Swap used (if swap exists):
  - WARN if `> 25%`
  - CRITICAL if `> 40%`
- Disk root used (%):
  - WARN if `> 85%`
  - CRITICAL if `> 92%`
- Load ratio (`load1 / cpu_cores`):
  - WARN if `> 1.5`
  - CRITICAL if `> 2.0`
- OOM events in last 30 minutes:
  - CRITICAL if `>= 1`
- Gateway restarts:
  - WARN if `restart_events_30m >= 1`
  - CRITICAL if `restart_events_10m >= 3`

If you change these thresholds, verify that safe-mode is not flapping (WARN/CLEAR transitions every run).

## How To Check Locally

- Run the probe:
  - `python3 scripts/host_safety_probe.py`
  - Outputs either `NO_REPLY` (healthy and unchanged) or a `HOST_SAFETY ...` line.

- Inspect safe-mode flag:
  - `cat data/safe_mode.json`

- Check cron job history:
  - `openclaw cron runs --id f882cf04-9d94-468f-87b2-561cf8aaa834 --limit 20`

## How Jobs Should Use Safe Mode

Fast gate:
- `python3 scripts/safe_mode_guard.py`
  - prints `NO_REPLY` when safe-mode is active
  - prints `CLEAR ...` when safe-mode is inactive

Wrapper:
- `python3 scripts/safe_mode_guard.py -- <command> [args...]`
  - if safe-mode is active: prints `NO_REPLY` and exits 0 (skips command)
  - else: execs the command and returns its exit code

## Recovery Playbook (Common)

If safe-mode is active, prioritize restoring headroom before running heavy jobs:

- Disk pressure:
  - Identify top offenders: `du -sh ~/.openclaw/workspace/* | sort -h | tail`
  - Prune large transient artifacts (tmp logs, tarballs) first.

- CPU/load:
  - Check what is hot: `top -o %CPU` (or `ps -eo pid,pcpu,pmem,cmd --sort=-pcpu | head`)
  - Reduce cron cadence temporarily if multiple heavy jobs overlap.

- Memory pressure:
  - Check memory: `free -h`
  - Restart runaway services (gateway/chromium) if necessary.

Always re-run `python3 scripts/host_safety_probe.py` after mitigation.
