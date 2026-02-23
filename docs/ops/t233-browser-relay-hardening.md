# T233 — Browser Relay Device-Token Mismatch Hardening

## Problem
Intermittent browser-control failures with:
- `gateway closed (1008): unauthorized: device token mismatch`

This usually indicates:
- `~/.openclaw/openclaw.json` -> `gateway.auth.token`
- does not match
- `~/.openclaw/identity/device-auth.json` -> `tokens.operator.token`

---

## 1) Deterministic healthcheck (manual)

```bash
python3 /home/ubuntu/.openclaw/workspace/scripts/browser_relay_token_repair.py
```

Expected output:
- `OK token_match`
- `MISMATCH ... WOULD_REPAIR ...`

JSON mode (for automation):

```bash
python3 /home/ubuntu/.openclaw/workspace/scripts/browser_relay_token_repair.py --json
```

Expected JSON fields:
- `ok` (`true` when matched)
- `mismatch` (`true` on risk)
- `note` (`token_match` / `device_token_mismatch_risk`)
- token prefixes (`gatewayTokenPrefix` / `operatorTokenPrefix`) for quick comparison

---

## 2) Deterministic self-heal

If healthy mismatch is reported:

```bash
python3 /home/ubuntu/.openclaw/workspace/scripts/browser_relay_token_repair.py --apply
```

This script:
1. backs up `~/.openclaw/openclaw.json`
2. copies `tokens.operator.token` into `gateway.auth.token`
3. restarts gateway (`openclaw gateway restart`)
4. exits non-zero only on repair/read/IO failure

If restart fails, re-run `openclaw gateway status` and inspect the log (`openclaw dashboard` logs path in your service status output).

---

## 3) Browser-debug runbook (Hermes-ready)

Goal: prove Chrome control works end-to-end and produce screenshot + console evidence.

```bash
# Baseline host health
openclaw status
openclaw gateway status

# Browser profile/state
openclaw browser --browser-profile chrome start
openclaw browser --browser-profile chrome status
openclaw browser --browser-profile chrome tabs
```

Expected:
- browser status running/`cdpReady=true`
- at least one tab listed when a Chrome tab has OpenClaw extension badge ON

### Control-path checks (same tab)

1. Open known targets:
```bash
openclaw browser --browser-profile chrome open https://example.com
openclaw browser --browser-profile chrome navigate https://openclaw.ai
```

2. Snapshot + ref check:
```bash
openclaw browser --browser-profile chrome snapshot --format aria --limit 120
openclaw browser --browser-profile chrome errors
openclaw browser --browser-profile chrome console
```

3. Capture artifact for dashboard regression debugging:
```bash
openclaw browser --browser-profile chrome screenshot
openclaw browser --browser-profile chrome console --level error
```

Notes:
- Keep both snapshot **and** console output in a task artifact file:
```bash
python3 /home/ubuntu/.openclaw/workspace/scripts/browser_relay_token_repair.py --json > /tmp/t233-browser-health.json
openclaw browser --browser-profile chrome snapshot --format aria > /tmp/t233-browser-snapshot.txt
openclaw browser --browser-profile chrome console > /tmp/t233-browser-console.txt
```
- If action/inspect fails on HTTPS only, run explicit scheme checks (`http://example.com` vs `https://example.com`) and compare.
- If snapshot/act fails with stale target id errors, re-run `openclaw browser --browser-profile chrome tabs` and use the freshest target id.

---

## Dashboard visibility
`task_state_export.py` emits `browserRelayHealth` for `/task-dashboard` telemetry.
When mismatched, dashboard now shows:
- `ok` (boolean)
- `mismatch` (boolean)
- token prefixes (`gateway` / `operator`)
- `note` (`token_match` / `device_token_mismatch_risk`)

This is a low-noise signal in the dashboard, so operators don't need Telegram spam to catch the issue.
