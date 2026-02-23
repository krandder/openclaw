# OpenClaw 2026.2.15 Canary Upgrade Plan + Rollback

## Scope
Deterministic canary flow for upgrading OpenClaw to npm `2026.2.15` with explicit go/no-go checks and rollback triggers.

## Preconditions (must pass)
1. Gateway is healthy:
   - `openclaw gateway status` returns `Runtime: running` and `RPC probe: ok`.
2. Control plane is healthy:
   - `openclaw status` returns reachable gateway and no critical runtime failure.
3. Pre-upgrade snapshot exists and is timestamped:
   - Path pattern: `backups/openclaw-upgrade/<UTC_TS>/`
   - Required artifacts:
     - `manifest.txt`
     - `openclaw_status.txt`
     - gateway config snapshot (`~/.openclaw/openclaw.json` copy)
4. Maintenance window declared (low traffic).

## Backup procedure (before upgrade)
1. Create `SNAP_TS=$(date -u +%Y%m%dT%H%M%SZ)`.
2. Create directory: `backups/openclaw-upgrade/$SNAP_TS`.
3. Capture:
   - `openclaw status --all > .../openclaw_status.txt`
   - `openclaw gateway status > .../gateway_status.txt`
   - `cp ~/.openclaw/openclaw.json .../openclaw.json.pre`
4. Write `manifest.txt` with timestamp + operator + current version line.

## Canary execution (single host)
1. Confirm preconditions and backup complete.
2. Run upgrade:
   - `openclaw update`
3. Wait for service restart and stabilize.
4. Post-checks (all required):
   - `openclaw gateway status` shows running + RPC probe ok.
   - `openclaw status` shows gateway reachable and no startup failure.
   - Trigger one internal cron run (`Task worker`) and confirm normal completion.
   - Verify Telegram ingress/egress on test chat (no regressions).

## Rollback triggers (any one = rollback)
- Gateway fails to start or probe after retry window (5 minutes).
- Critical command path broken (`openclaw status`/session routing unavailable).
- Worker cron fails repeatedly after upgrade (2 consecutive failed runs).
- Message ingress/egress regression on primary channel.

## Rollback procedure
1. Stop gateway service:
   - `openclaw gateway stop`
2. Restore prior package version (pin previous known good version from snapshot manifest/log).
3. Restore config if changed:
   - `cp backups/openclaw-upgrade/<SNAP_TS>/openclaw.json.pre ~/.openclaw/openclaw.json`
4. Start gateway service:
   - `openclaw gateway start`
5. Validate with:
   - `openclaw gateway status`
   - `openclaw status`
6. Log incident + root cause in `5WHY.md` if rollback was needed.

## Dry-run verification (no mutation) completed
Executed read-only checks on this host:
- `openclaw status` (update availability + gateway reachability confirmed)
- `openclaw gateway status` (running + RPC probe ok confirmed)
- Existing pre-upgrade snapshot found at `backups/openclaw-upgrade/20260216T053807Z/`.

No version/config mutation performed during this dry-run.
