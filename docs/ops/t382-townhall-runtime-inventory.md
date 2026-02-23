# T382 — TownHall :3001 runtime wiring inventory (2026-02-18)

## Service/runtime
- `townhall-mvp.service` is active under user systemd and has been running continuously since 2026-02-16 20:12:52 UTC.
- Main process: `python3 /home/ubuntu/.openclaw/workspace/scripts/townhall_mvp_server.py`.
- Listener config in code: `HOST="0.0.0.0"`, `PORT=3001` (public bind on host interfaces unless upstream firewall restricts).

## App entrypoint + storage
- Server entrypoint: `scripts/townhall_mvp_server.py`.
- Data path: `data/townhall-mvp/` (adapter-managed proposals/bonds + `activity.jsonl`).
- Adapter mode is env-driven (`TOWNHALL_ADAPTER`, default `mock`) via `scripts/townhall_adapter.py`.

## HTTP surface observed in code
- Health/info: `GET /healthz`, `GET /api/adapter`.
- Proposal APIs: `GET /api/proposals`, `POST /api/proposals`, `GET /api/proposals/{id}`, `PATCH /api/proposals/{id}/status`, `PATCH /api/proposals/{id}/settlement`.
- Bond APIs: `GET /api/bonds`, `POST /api/bonds`, `GET /api/bonds/summary`.
- Activity API: `GET /api/activity`.
- Agent action APIs: `POST /api/actions/{createProposal|placeBond|closeProposal|upgradeProposalFutarchyReady}`.
- UI routes: `/`, `/proposals`, `/bonds`, `/activity` (single-page HTML from same server).

## Watchdog coupling
- `systemd/dashboard-watchdog.service` points to `--base-url http://127.0.0.1:3001` and enforces latency/failure thresholds.
- This indicates :3001 availability is monitored and can trigger remediation logic in watchdog flow.

## Immediate implications for T363 parent plan
1. Runtime wiring is already present and stable (service + APIs + local storage + watchdog).
2. Next child slice should focus on canonical bond/proposal schema mapping compatibility (T383) before implementation patch drafting (T384).
3. Security note remains: explicit `0.0.0.0:3001` bind should be considered in hardening/runbook checks during verification (T385).
