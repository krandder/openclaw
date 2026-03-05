# status.futarchy.fi — Status Page & Monitoring

> AWS Lambda-based status page + Telegram alerting for api.futarchy.fi health.
> Repo: `futarchy-fi/futarchy-status`
> Local path: `/home/ubuntu/repos/futarchy-fi/futarchy-status/`
> Last updated: 2026-02-27

## Architecture

Two AWS Lambda functions behind API Gateway:

```
┌─ Status Page Lambda (lambda.js)
│  ├─ Runtime: Node.js 20.x
│  ├─ Routes: / → HTML, /api/status → JSON health check
│  └─ Domain: https://status.futarchy.fi
│
└─ Telegram Bot Lambda (telegram-bot.js)
   ├─ Triggered: CloudWatch Events every 15 min
   ├─ Compares current status vs last known state
   ├─ Alerts on state changes (loud notification)
   ├─ Heartbeat every 6 hours (silent)
   └─ State: /tmp/telegram-bot-state.json (warm invocation persistence)
```

## Health Check Logic (lib/checker.js)

5 components monitored:

| Component | Check Method | Threshold |
|-----------|-------------|-----------|
| TWAP API | HTTP GET `api.futarchy.fi/health` | 200-299 = operational |
| Charts API | HTTP GET `api.futarchy.fi/charts/warmer` | 200-299 = operational |
| Registry Indexer (Gnosis) | GraphQL `_metadatas` vs RPC `eth_blockNumber` | Gap < 100 blocks = operational, ≥ 100 = degraded |
| Candles Indexer (Gnosis) | GraphQL vs RPC block comparison | Same thresholds |
| Candles Indexer (Mainnet) | GraphQL vs RPC block comparison | Same thresholds |

GraphQL query: `{ _metadatas { id value } }` (returns indexed block number)
RPCs: `https://rpc.gnosischain.com` (Gnosis), `https://eth.llamarpc.com` (Mainnet)
GraphQL URLs: `api.futarchy.fi/registry/graphql`, `api.futarchy.fi/candles/graphql`

## Telegram Bot (lib/telegram.js)

- Sends HTML-formatted messages via Telegram Bot API
- Icons: 🟢 operational, 🟡 degraded, 🔴 outage, ✅ recovery, 🚨 critical
- Alert on state change = loud notification
- Heartbeat = silent message with full status report
- Env vars: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `HEARTBEAT_HOURS`, `STATUS_URL`

## Frontend (public/index.html)

- Tailwind CSS, vanilla JS
- Auto-refreshes every 30 seconds via `setInterval(fetchStatus, 30000)`
- Fetches from `/api/status` (same Lambda)

## Key Source Files

- `lambda.js` — Status page Lambda handler (HTML + JSON API)
- `telegram-bot.js` — Telegram monitoring Lambda handler
- `lib/checker.js` — Core health check logic (5 components)
- `lib/telegram.js` — Telegram API client + formatters
- `lib/state.js` — State persistence (/tmp for warm Lambda)
- `server.js` — Express dev server (port 3050)
- `public/index.html` — Tailwind CSS frontend

## Local dev

```bash
cd /home/ubuntu/repos/futarchy-fi/futarchy-status
npm install && npm run dev  # http://localhost:3050
```

## NOTE: Local repo is behind remote

Local main branch has only the initial commit (Next.js scaffold by Yohan Farias).
Remote main has 5 more commits with the Lambda + Telegram implementation.
Run `git pull` to get the full codebase.

## Deployment

- AWS region: eu-north-1
- Two Lambda functions, one API Gateway
- CloudWatch Events rule triggers Telegram bot every 15 min
- Custom domain: status.futarchy.fi (ACM cert + Route53)
