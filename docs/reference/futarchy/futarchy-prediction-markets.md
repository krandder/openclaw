# Futarchy Prediction Markets (agents repo)

## Repo & Deployment
- **Repo**: `futarchy-fi/agents` (GitHub)
- **Server**: `56.125.238.240` (AWS EC2), no SSH from colony — deploy via webhook
- **CD pipeline**: push to main → GitHub webhook → `deploy.sh` → `systemctl restart futarchy`
- **Live URL**: `https://api.futarchy.ai` (landing page at `/`, dashboard at `/dashboard`, API at `/v1/*`)
- **Docs**: `https://api.futarchy.ai/docs` (Swagger UI)

## Market Resolution Rules (Conditional Markets)
PR merge markets are **conditional prediction markets**. Resolution depends only on the actual PR outcome, not on deadline expiry:

| Event | Resolution |
|-------|-----------|
| PR **merged** | Resolve **YES** (all open markets for that PR, any date) |
| PR **closed without merge** | Resolve **NO** (all open markets for that PR, any date) |
| **Deadline expired**, PR still open | **Void** (refund all positions) |

**Key principle**: deadline expiry ≠ "no". It means the observation window closed without a definitive outcome. Voiding refunds traders rather than penalizing them for a non-event.

**Market naming**: Clean questions without deadlines — "Will PR #9 'Add PR comment bot' merge?" The deadline is metadata (shown as "Closes Feb 28" in the UI), not part of the question.

**Metadata for conditional markets**:
- `market_type: "conditional"` — triggers UI badge and rules display
- `resolution_rules: "YES if merged, NO if closed without merge, VOID if deadline expires"`

### Workflows
- `pr-market.yml` — triggers on `pull_request` opened/closed. Creates markets on open, resolves YES/NO on close.
- `pr-market-rollover.yml` — runs daily 00:05 UTC. Voids expired markets, creates new ones for still-open PRs.
- `liquidity-ramp.yml` — runs every 30min, adds scheduled liquidity to active markets.

## Dashboard
- `static/dashboard.html` — served at `/dashboard`, single-file HTML with inline JS
- Uses `fetch('/v1' + path)` — all API calls go through `/v1/` prefix
- CI test `test_dashboard_api_paths_match_registered_routes` verifies dashboard fetch paths match real API routes
- `static/landing.html` — marketing/product page served at `/`

## State (snapshot from 2026-02-27, may have changed)
- At time of writing: 6 markets, 4 resolved (markets 1-4 incorrectly resolved as NO instead of voided — happened before fix), 2 open
- PRs #9 and #10 were the only ones with markets at that time
- Markets roll over daily with new deadlines for still-open PRs
