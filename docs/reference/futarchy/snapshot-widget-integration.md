# Snapshot Futarchy Widget Integration

## Production Widget (master branch)

- Repo: `snapshot-labs/sx-monorepo`, file: `apps/ui/src/components/Widget/Futarchy.vue`
- Simple price-only widget — shows spot, conditional yes/no prices, link to futarchy.fi
- No chart (chart is only in PRs below)
- API: `stag.api.tickspread.com/api/v1/market-events/proposals/{snapshot_id}/prices`
- **Critical**: Response MUST include `"status": "ok"` at top level — widget does `if (resJson.status !== 'ok') return;`
- Whitelisted spaces: `kleros.eth`, `paraswap-dao.eth`

## PR #1947 (current, replaces #1879)

- **Repo**: `snapshot-labs/sx-monorepo`, PR from `arthy-lima-developer/sx-monorepo` fork, branch `fabien/futarchy-next`
- **Title**: "feat(ui): upgrade futarchy chart — unified API, spot overlay, currency toggle"
- **Files**: `Chart.vue`, `Futarchy.vue`, `useFutarchy.ts`
- **API**: Uses unified chart endpoint: `GET api.futarchy.fi/charts/api/v2/proposals/{id}/chart?minTimestamp=X&maxTimestamp=Y&includeSpot=false`
- **Two-phase loading**: YES/NO candles render immediately, spot candles merge asynchronously via separate fetch
- **Start time**: Frontend reads `timeline.chart_start_range` from API response and back-fills a synthetic candle at that timestamp if candles start later
- **Spot fetch**: Uses `loadSpotAsync(ticker, effectiveStart)` — passes `chart_start_range` as `minTimestamp`
- **Currency toggle**: `$` / `sDAI` switch with rate conversion
- **Deploy preview**: Netlify deploy previews at `deploy-preview-{N}--snapshot-livenet.netlify.app` (exact N varies per PR — check Netlify)

## DNS: tickspread.com

- We control it: Route53 zone `Z03469863NS4GHKOVMWE0`
- `stag.api.tickspread.com` — alias to ELB `dev-tickspread-950421679.sa-east-1.elb.amazonaws.com`

## AWS Infrastructure (sa-east-1)

All three servers are in the same AWS account, same region (sa-east-1):

| Name | IP | Instance ID | Role |
|------|-----|-------------|------|
| `[PROD] Backend` | `18.229.197.237` | `i-0a788161eae10fb98` | Tickspread API (stag.api.tickspread.com) |
| `Futarchy API` | `56.125.238.240` | `i-0f8ce2910ea456e4f` | api.futarchy.fi — all services including Charts API (Express on :3030) |
| `Claw` | `56.125.38.221` | `i-0f08d468f6d220d79` | Colony box (this server) — ops.futarchy.ai, metadata.futarchy.ai |

- SSH to tickspread box: `ssh -i ~/.ssh/futarchy-deploy ubuntu@18.229.197.237`
- SSH to futarchy API box: `ssh -i ~/.ssh/futarchy-deploy ubuntu@56.125.238.240` (or `ssh futarchy` from Kelvin's Mac)
- api.futarchy.fi/charts runs on the Futarchy API EC2 (Express on :3030, proxied by Caddy)
- futarchy-charts repo (now `futarchy-api` on GitHub) is deployed on this box. Deploy: manual `git pull` + restart.
- Colony box does NOT have SSH access to this server — Kelvin deploys manually

## futarchy-charts API compatibility

- Repo: `/home/ubuntu/repos/futarchy-fi/futarchy-charts/`
- Endpoint: `GET /api/v1/market-events/proposals/:proposalId/prices`
- Handler: `src/routes/market-events.js` → `handleMarketEventsRequest`
- Response includes: event_id, conditional_yes/no (price_usd, pool_id), spot, company_tokens, timeline, volume
- 2026-03-02: Added `status: 'ok'` to top-level response for Snapshot widget compatibility

## Proposal Metadata Contracts (FutarchyProposalMetadata)

- Per-proposal clones with `owner` and `editor` roles
- ABI: `owner()`, `editor()`, `transferOwnership(address)`, `setEditor(address)`, `metadata()`, `updateExtendedMetadata(string,string)`
- Metadata contract address = `id` field from registry GraphQL `proposalentities`
- Registry GraphQL: `POST https://api.futarchy.fi/registry/graphql`
- Schema fields: `id`, `proposalAddress`, `title`, `owner`, `editor`, `metadata`, `metadataURI`, `createdAtTimestamp`
- Note: field is `title` NOT `marketName` (common mistake)

## Stale Metadata Cleanup (2026-03-02)

- 7 proposals had stale `snapshot_id` and/or `visibility:hidden`
- GIP-149 `snapshot_id` was shared by 3 proposals (only #430 at 0x47c8... is correct)
- Cleaned #429 (0xbeB1...) and 0xb97d... — removed snapshot_id via updateExtendedMetadata
- Checkpoint indexer picks up changes in ~seconds
