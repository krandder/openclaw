# T426 — Browser relay AWS↔Mac tunnel audit + fix (deterministic)

Purpose: validate end-to-end relay path for AWS-hosted Hermes to control Kas Mac Chrome (`profile=chrome`) and provide deterministic diagnostics + failure signatures.

## Scope
- AWS node: openclaw gateway/browser CLI and relay transport
- Mac node (optional): `openclaw browser ... --browser-profile chrome` via SSH
- Signal path: attachment handshake → relay transport → tab registration in `profile=chrome`

## Quick deterministic audit command

From AWS host:

```bash
python3 scripts/browser_relay_aws_mac_audit.py \
  --profile chrome \
  --audit-url https://example.com \
  --openclaw-cmd openclaw \
  --evidence-dir /tmp/openclaw-browser-relay-audit \
  --pretty
```

If you need tunnel-level validation against Mac Chrome relay endpoint:

```bash
python3 scripts/browser_relay_aws_mac_audit.py \
  --profile chrome \
  --audit-url https://example.com \
  --tunnel-host <MAC_HOST_OR_IP> \
  --tunnel-port 9339 \
  --tunnel-timeout 2.5 \
  --pretty
```

If running direct SSH checks on Mac (recommended):

```bash
python3 scripts/browser_relay_aws_mac_audit.py \
  --profile chrome \
  --mac-ssh <user>@<mac-host> \
  --remote-openclaw-cmd /usr/local/bin/openclaw \
  --audit-url https://example.com \
  --pretty
```

The command always writes deterministic evidence JSON:
- default path: `/tmp/openclaw-browser-relay-audit/browser-relay-audit-<run_id>.json`
- `run_id` is a stable hash from audit parameters + outputs (easy to grep/join in logs)

---

## What each stage checks

1. **Gateway control-plane check**
   - Executes `openclaw gateway status` (and returns whether config/token path fails).
2. **Browser status check**
   - Executes `openclaw browser --browser-profile chrome status --json`.
   - Looks for `cdpReady` and cdp/websocket presence.
3. **Browser start check**
   - Executes `openclaw browser --browser-profile chrome start --json`.
4. **Tab registration check**
   - Opens `--audit-url` in Chrome via `open`.
   - Reads `tabs --json` and verifies at least one tab with matching URL.
5. **Tunnel check (optional)**
   - TCP probe to configured host:port (explicitly detects blocked/closed transport).
6. **Remote Mac check (optional)**
   - Reruns gateway + browser-status from `--mac-ssh` for extension-side verification.

---

## Failure signatures (deterministic)

The table maps signature patterns produced by the audit payload to root causes.

- `gateway_config_invalid`
  - Symptom: gateway step has `config_invalid=true` or `gateway.status` false.
  - Likely cause: broken local config (`openclaw.json` missing/invalid fields) or bad runtime environment.
- `token_mismatch`
  - Symptom: payload contains `1008` + `unauthorized`/`token mismatch`.
  - Likely cause: device token mismatch (`openclaw.json` vs `identity/device-auth.json`).
  - Fix: run `python3 scripts/browser_relay_token_repair.py --apply` (or equivalent internal token reconciliation).
- `browser_status_non_json`
  - Symptom: browser status output not parseable as JSON.
  - Likely cause: CLI crashes before JSON output (config/binary issues).
- `browser_cdp_not_ready`
  - Symptom: parsed `cdpReady` is false.
  - Likely cause: extension path / relay bridge not connected yet.
- `browser_missing_cdp_url`
  - Symptom: status lacks websocket/CDP endpoint in structured output.
  - Likely cause: browser-profile is not attached to bridge or browser not initialized.
- `no_tabs_registered`
  - Symptom: `tabs` returns empty list.
  - Likely cause: Chrome instance reachable but command execution path broken.
- `audit_tab_not_found`
  - Symptom: audit URL not present in tabs list after open.
  - Likely cause: profile mismatch, tab registration race, or extension command execution not routed to correct profile.
- `tunnel_unreachable`
  - Symptom: TCP probe fails for `--tunnel-host --tunnel-port`.
  - Likely cause: SSH/VPN/firewall forward broken, wrong host/port mapping, or stale listener.

---

## Deterministic low-noise verification sequence (manual)

Run these in order and compare against one evidence file:

```bash
python3 scripts/browser_relay_token_repair.py --json
python3 scripts/browser_relay_aws_mac_audit.py --profile chrome --audit-url https://example.com --pretty
```

Optional cross-host:

```bash
python3 scripts/browser_relay_aws_mac_audit.py \
  --profile chrome \
  --mac-ssh user@mac-host \
  --remote-openclaw-cmd /usr/local/bin/openclaw \
  --audit-url https://example.com \
  --pretty
```

If `browser_cdp_not_ready` persists, confirm manual extension attach on Mac:
1. Open Mac Chrome.
2. Open extension toolbar and ensure OpenClaw badge is **ON** and connected.
3. Re-run audit.

---

## Common remediation playbook

- Token mismatch
  - Run repair script in strict mode.
  - Restart gateway.
- Profile mismatch (tabs don’t appear in `chrome`)
  - Confirm command profile spelling and profile existence:
    - `openclaw browser profiles`
    - `openclaw browser --browser-profile chrome status`
  - Recreate profile only after backup if needed:
    - `openclaw browser delete-profile chrome` (only with explicit intention)
    - `openclaw browser create-profile chrome` then re-register Chrome extension target.
- Transport down
  - Re-open SSH tunnel and verify port mapping.
  - Confirm listener on remote host and no local firewall drop.

---

## Command-line options (audit helper)

- `--profile` (default `chrome`)
- `--audit-url` (default `https://example.com`)
- `--openclaw-cmd` (default `openclaw`)
- `--timeout` command timeout seconds
- `--register-tab / --no-register-tab` (default ON)
- `--tunnel-host` + `--tunnel-port` + `--tunnel-timeout`
- `--mac-ssh user@host`
- `--remote-openclaw-cmd`
- `--evidence-path` explicit or auto `--evidence-dir`
- `--pretty` for readable JSON output
