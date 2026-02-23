# T427 — Browser Relay Runbook: Recover `(!)` State Quickly

## Goal
Restore Browser Relay from `(!)`/degraded state with deterministic checks and minimal guesswork.

## Fast diagnosis matrix
1. **Tunnel/service degraded (fix first)** → verify local endpoints and host health before any browser attach attempt.
2. **Gateway down/unreachable** → restart gateway and re-check.
3. **Token mismatch risk** (`unauthorized: device token mismatch`) → repair token mapping and restart.
4. **No attached Chrome relay tab** (empty/incorrect tab visibility) → reattach via toolbar badge ON.
5. **HTTPS-only attach failure** (HTTP works, HTTPS fails) → check extension host permissions + URL scheme eligibility.
6. **Stale cached tab id** (`No tab with id ...`) → clear cached tab state and re-query active tab before retry.

## Recovery sequence (strict order)

### 1) Confirm baseline health (host)
```bash
openclaw status
openclaw gateway status
```
Expected:
- Gateway service `running`
- RPC probe `ok`
- Listener `127.0.0.1:18789`

### 2) Check browser relay token alignment
```bash
python3 /home/ubuntu/.openclaw/workspace/scripts/browser_relay_token_repair.py
```
Expected healthy output: `OK token_match`

If mismatch appears:
```bash
python3 /home/ubuntu/.openclaw/workspace/scripts/browser_relay_token_repair.py --apply
```
This repairs `gateway.auth.token` ↔ operator token and restarts gateway.

### 3) Verify Chrome relay tab registration
```bash
openclaw browser --browser-profile chrome tabs
```
Expected:
- Real Chrome tabs listed (non-empty output)
- Target tab appears in list

If tab is missing/not attached:
- On the target Chrome tab, click **OpenClaw Browser Relay** toolbar icon until badge shows **ON**.
- Re-run `openclaw browser --browser-profile chrome tabs`.

### 4) Quick action probe on the same tab
Use browser snapshot/act flow against the same target tab id.

CLI sanity (list-only):
```bash
openclaw browser --browser-profile chrome tabs
```
Tooling sanity in agent flow:
- snapshot (profile `chrome`)
- lightweight action (click/console read) on same `targetId`

Expected:
- No unauthorized relay error
- Snapshot/act resolves element refs normally

### 5) HTTP vs HTTPS diagnostic branch (attach path)
Run quick matrix in this order:
1. `http://example.com` (control)
2. `https://example.com`
3. `https://google.com`
4. forbidden scheme (`chrome://extensions`)

Interpretation:
- **HTTP pass + HTTPS fail** → likely extension host-permission/scheme filter regression; inspect relay extension host permissions and attach eligibility checks.
- **HTTP+HTTPS fail together** → not scheme-specific; return to token/tunnel/attach baseline steps.
- **forbidden scheme attaches instead of explicit reject** → bug: forbidden-scheme filter missing/bypassed.

### 6) Forbidden schemes and stale-tab recovery
Expected forbidden schemes to reject with explicit message (not generic attach timeout):
- `chrome://*`
- `chrome-extension://*`
- `devtools://*`

Expected stale-tab signature:
- `No tab with id <N>`

Recovery action for stale tab id:
1. Clear cached selected tab state in relay flow.
2. Re-query active tab list (`openclaw browser --browser-profile chrome tabs`).
3. Re-run snapshot/action using freshly discovered `targetId`.
4. If it repeats, re-toggle toolbar badge ON on target tab and retry once.

### 7) Tunnel/service health checks (if still degraded)
```bash
curl -fsS http://127.0.0.1:3000/api/healthz
curl -fsS http://127.0.0.1:3000/api/state.json | head
```
Expected:
- healthz returns OK
- state endpoint responds quickly without connection errors

If failing repeatedly, inspect service:
```bash
systemctl --user status task-dashboard.service --no-pager
journalctl --user -u task-dashboard.service -n 80 --no-pager
```

## Known failure signatures → action
- `gateway closed (1008): unauthorized: device token mismatch`
  - Run token repair check/apply script; re-test.
- Browser tools show no chrome target tab
  - Reattach relay via toolbar icon ON on the target tab.
- `No tab with id <N>`
  - Treat as stale tab-id cache; clear cached tab selection, re-query tabs, retry once with fresh target.
- HTTP attach succeeds but HTTPS attach fails
  - Validate relay extension host permissions include HTTPS and verify scheme filter allows `https://` while rejecting forbidden internal schemes.
- Forbidden schemes (`chrome://`, `chrome-extension://`, `devtools://`) do not return explicit reject
  - Add/restore explicit forbidden-scheme guard in attach path; do not attempt attach.
- Repeated dashboard watchdog restarts / localhost:3000 failures
  - Fix dashboard bind/health endpoint issue first; then re-run relay flow.

## Evidence files (this run)
- `data/t427-openclaw-status.txt`
- `data/t427-gateway-status.txt`
- `data/t427-browser-tabs-chrome.txt`

## Done criteria
- Deterministic restart/repair order documented.
- Extension reattach path explicit.
- Tunnel health commands included with expected outputs.
- Failure signatures mapped to exact operator actions.
