# T233 — Browser Relay Device-Token Mismatch Hardening

## Problem
Intermittent browser control failures with:
- `gateway closed (1008): unauthorized: device token mismatch`

This usually happens when:
- `~/.openclaw/openclaw.json` → `gateway.auth.token`
- does not match
- `~/.openclaw/identity/device-auth.json` → `tokens.operator.token`

## Deterministic check/repair

### Check only
```bash
python3 /home/ubuntu/.openclaw/workspace/scripts/browser_relay_token_repair.py
```

Possible outputs:
- `OK token_match`
- `MISMATCH ... WOULD_REPAIR ...`

### Apply repair + restart
```bash
python3 /home/ubuntu/.openclaw/workspace/scripts/browser_relay_token_repair.py --apply
```

This will:
1. backup `~/.openclaw/openclaw.json`
2. sync `gateway.auth.token` to operator token
3. restart gateway

## Browser control verification recipe

1. Ensure relay-attached tab is ON (Chrome extension badge ON).
2. Verify chrome profile tabs:
```bash
openclaw browser tabs --profile chrome
```
3. Snapshot test (via tool/CLI equivalent).
4. Console read test.
5. One simple act/click test.

## Dashboard visibility
`task_state_export.py` now emits `browserRelayHealth` and dashboard telemetry shows:
- `ok`
- `mismatch`
- token prefixes (non-secret)
- note (`token_match` or `device_token_mismatch_risk`)

So mismatch risk is visible without spamming Telegram.
