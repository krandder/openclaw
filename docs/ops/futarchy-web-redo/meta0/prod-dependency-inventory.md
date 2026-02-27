# T605 — Production Dependency Inventory (META-0)

Date: 2026-02-26 UTC  
Parent: T595 (WEBREDO META-0)  
Source plan: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## Scope

Inventory of live production dependencies required by Futarchy surfaces (web frontends, market data, contract interactions, and runtime platform).

## Evidence index (commands/artifacts)

- **E1** `read /home/ubuntu/repos/futarchy-fi/futarchy-web/.env.example`
  - shows `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, `NEXT_PUBLIC_RPC_URL`, `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_GA_MEASUREMENT_ID`.
- **E2** `read /home/ubuntu/repos/futarchy-fi/futarchy-web/src/providers/providers.jsx`
  - shows wallet auth stack (RainbowKit/Wagmi), WalletConnect `projectId`, Safe wallet config, and RPC fallback endpoint lists.
- **E3** `read /home/ubuntu/repos/futarchy-fi/futarchy-charts/src/config/endpoints.js`
  - confirms checkpoint endpoints are primary mode and legacy graph-node endpoints marked broken.
- **E4** `read /home/ubuntu/repos/futarchy-fi/futarchy-subgraphs/CHECKPOINT_SETUP.md`
  - documents checkpoint topology, ports, RPC env vars, and Postgres dependencies.
- **E5** `read /home/ubuntu/repos/futarchy-fi/futarchy-subgraphs/CHECKPOINT_USAGE.md`
  - documents production GraphQL endpoints (`api.futarchy.fi/registry/graphql`, `/candles/graphql`) and runtime env vars.
- **E6** `tail -n 120 /home/ubuntu/.openclaw/workspace/logs/watchdog.log`
  - repeated `slo_fail=4`, allocation unknown, regular health loop activity.
- **E7** `read /home/ubuntu/.openclaw/workspace/data/task-dashboard/exporter-heartbeat.json`
  - exporter heartbeat currently healthy.
- **E8** `read /home/ubuntu/.openclaw/workspace/data/cron-health.json`
  - cron health summary present.
- **E9** `read /home/ubuntu/.openclaw/workspace/docs/ops/futarchy-web-redo/meta0/repo-ownership-map.json`
  - maintainer/ownership confidence inputs for dependency owner mapping.

## Health confidence legend

- **🟢 Green**: direct signal indicates currently healthy and/or low criticality impact.
- **🟡 Yellow**: partially observed, degraded/unknown confidence, or no explicit owner/SLA.
- **🔴 Red**: currently showing recurrent degradation in active signals.

---

## Dependency inventory

### 1) Supabase (project `nvhqdqtlsdboctqjcelq`)
- **Type:** Data backend (market/event linkage + app data)
- **Used by:** `futarchy-web` / `interface` lineage
- **Owner:** Data/Frontend shared; inferred maintainer signals `nicscl` + `yohan` (confidence: low/medium; no CODEOWNERS)
- **SLA expectation:** No formal SLA found; de-facto expectation = user flows should not hard-fail when Supabase is slow/unavailable.
- **Blast radius:** Market metadata and some proposal-linked UI paths degrade or break.
- **Fallback path:** Partial fallback via non-Supabase sources exists in codebase/history, but no explicit production failover runbook found.
- **Credential location class:** Frontend public env (`NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`) + platform environment variables.
- **Monitoring source:** Indirect only (watchdog SLO aggregate, incidents); no Supabase-specific health check found.
- **Health confidence:** **🟡 Yellow** (configured and live, but no explicit dedicated monitor/owner).
- **Evidence:** E1, E6, E9

### 2) Checkpoint Registry GraphQL (`https://api.futarchy.fi/registry/graphql`)
- **Type:** Core production API dependency (registry/org/proposal metadata)
- **Used by:** Frontends + charts/data layer
- **Owner:** `futarchy-subgraphs` data-plane pod; inferred maintainer signal `arthy-lima-developer` (low confidence)
- **SLA expectation:** No formal SLA; practical expectation = high availability for proposal discovery and metadata hydration.
- **Blast radius:** Proposal discovery and metadata resolution fail across app/townhall surfaces.
- **Fallback path:** Legacy graph-node path exists historically but explicitly marked broken in charts config; no safe production fallback documented.
- **Credential location class:** Service endpoint in app/runtime config; RPC and DB creds in checkpoint service env/docker compose.
- **Monitoring source:** Watchdog SLO aggregate + service logs/incidents (no separate registry-only detector).
- **Health confidence:** **🟡 Yellow** (core dependency with active monitoring, but unresolved SLO failures and ownership gap).
- **Evidence:** E3, E4, E5, E6, E9

### 3) Checkpoint Candles GraphQL (`https://api.futarchy.fi/candles/graphql`)
- **Type:** Core production API dependency (market prices/candles/swaps)
- **Used by:** Market charts/trading UI
- **Owner:** Shared `futarchy-charts` + `futarchy-subgraphs`; inferred maintainer signal `nicscl` / `arthy-lima-developer` (medium/low confidence)
- **SLA expectation:** No formal SLA; practical expectation = near-real-time data availability for trading/price views.
- **Blast radius:** Chart panels, market pricing, and derived analytics become stale/unusable.
- **Fallback path:** None confirmed for production (legacy graph-node route marked broken in active config).
- **Credential location class:** Endpoint config + checkpoint env vars for upstream RPC and DB.
- **Monitoring source:** Watchdog SLO checks and incident stream (aggregate), no candles-specific synthetic check.
- **Health confidence:** **🔴 Red** (recurrent SLO failure signal in watchdog loop with no proven automatic service-level fallback).
- **Evidence:** E3, E4, E5, E6

### 4) Gnosis RPC providers (primary chain execution)
- **Type:** External blockchain RPC dependency
- **Used by:** Frontends, orchestrator, checkpoint indexers
- **Owner:** Contracts/Data shared (FAO + orchestrator + subgraphs), no formal owner file
- **SLA expectation:** No internal SLA found; expected to tolerate provider instability via multi-endpoint fallback where implemented.
- **Blast radius:** Wallet reads/writes, indexer progress, and market updates degrade or halt.
- **Fallback path:** Multiple fallback endpoints in frontend provider config; checkpoint docs support overriding RPC env vars (Infura/Alchemy/etc).
- **Credential location class:** App env vars and service env (`RPC_URL`, `GNOSIS_RPC_URL`).
- **Monitoring source:** Indirect (watchdog SLO/task health), no direct RPC probe in current watchdog script.
- **Health confidence:** **🟡 Yellow** (fallback exists, but monitor/owner clarity incomplete).
- **Evidence:** E2, E4, E5

### 5) Ethereum Mainnet RPC providers (cross-chain candles/indexing)
- **Type:** External blockchain RPC dependency
- **Used by:** Proposals-candles checkpoint, some SDK utilities
- **Owner:** Data-plane (`futarchy-subgraphs` / `futarchy-charts`) inferred, low confidence
- **SLA expectation:** No formal SLA; expected to keep indexer sync for ETH-side pools.
- **Blast radius:** Cross-chain pool ingestion/candles incomplete; ETH market data stale.
- **Fallback path:** Default free RPC plus override for paid provider in env (`MAINNET_RPC_URL`).
- **Credential location class:** Service env vars and docker compose runtime.
- **Monitoring source:** No dedicated monitor observed; only aggregate SLO and operator logs.
- **Health confidence:** **🟡 Yellow**.
- **Evidence:** E2, E4, E5

### 6) Wallet auth stack (RainbowKit + Wagmi + WalletConnect relay + Safe app)
- **Type:** User authentication/session dependency (wallet-based)
- **Used by:** Frontend login/connect flow
- **Owner:** Frontend team (`futarchy-web` maintainers), no explicit ownership manifest
- **SLA expectation:** No formal SLA; expectation = wallet connect remains available on desktop/mobile wallets.
- **Blast radius:** Users cannot connect/sign/submit tx; app effectively unusable for trading/governance actions.
- **Fallback path:** Multiple wallet connectors configured (MetaMask, WalletConnect, Trust, Rainbow, Safe).
- **Credential location class:** WalletConnect project ID in frontend code; runtime wallet provider infrastructure external.
- **Monitoring source:** No connector-specific synthetic checks observed.
- **Health confidence:** **🟡 Yellow** (connector redundancy exists, but no explicit health monitor).
- **Evidence:** E2, E9

### 7) Analytics (GA4)
- **Type:** Observability/business analytics dependency
- **Used by:** Frontend telemetry
- **Owner:** Frontend/product, not explicitly assigned
- **SLA expectation:** Best-effort (non-blocking).
- **Blast radius:** Product analytics gaps only; no transaction/runtime correctness impact.
- **Fallback path:** None required for runtime correctness.
- **Credential location class:** Public frontend env (`NEXT_PUBLIC_GA_MEASUREMENT_ID`) and hosting env configuration.
- **Monitoring source:** None identified in watchdog/incident pipeline.
- **Health confidence:** **🟢 Green** (non-critical dependency, low runtime blast radius).
- **Evidence:** E1

### 8) Checkpoint infra services (Dockerized indexers + Postgres 5434/5435)
- **Type:** Internal infra/runtime services backing production APIs
- **Used by:** `api.futarchy.fi` registry/candles GraphQL paths
- **Owner:** Data-plane team (subgraphs/charts) inferred; no explicit on-call file
- **SLA expectation:** No formal published SLA; operational expectation = continuous sync and query availability.
- **Blast radius:** Full market data and registry APIs degrade when indexers/DB lag or fail.
- **Fallback path:** Reset/resync procedure documented; no hot standby/failover documented.
- **Credential location class:** Docker compose env and service-level runtime vars; DB credentials in compose/runtime files.
- **Monitoring source:** Aggregate SLO monitoring + operator logs; no explicit per-indexer liveness SLI found in watchdog.
- **Health confidence:** **🟡 Yellow**.
- **Evidence:** E4, E5, E6

### 9) Hosting/runtime platform (Next.js deployment target: Vercel/self-host)
- **Type:** Frontend serving platform
- **Used by:** Web surfaces (`app.futarchy.fi`, related frontends)
- **Owner:** Frontend/infra shared; explicit owner not declared
- **SLA expectation:** No formal SLA in repo docs; expected high availability for user-facing pages.
- **Blast radius:** Total web access outage if hosting/deploy path fails.
- **Fallback path:** Repo docs mention alternate deployment path (self-host/PM2/Docker) if Vercel unavailable.
- **Credential location class:** Hosting provider project env vars + deployment tokens outside repo.
- **Monitoring source:** Indirect via watchdog dashboard SLO and service checks.
- **Health confidence:** **🟡 Yellow** (deployment paths documented but ownership/SLO not formalized).
- **Evidence:** E1, E6, E9 and `PROJECT_DOCUMENTATION.md` deployment section in futarchy-web.

---

## Cross-cutting findings

1. **Ownership is the dominant risk**: dependencies are discoverable, but owner-of-record is missing or inferred in most critical services.
2. **Data-plane confidence is weakest**: candles/registry are mission-critical and currently show recurring SLO failure signals.
3. **Credential classes are mostly environment-driven**: no secret values needed for this audit; storage classes are `.env`/platform env/service runtime env.
4. **Monitoring is mostly aggregate**: watchdog checks provide useful global signal, but dependency-specific probes are sparse.

## Recommended immediate follow-ups (for META-0 quality gate)

1. Add explicit owner + backup owner to each dependency row in a machine-readable registry.
2. Add dedicated synthetic probes for:
   - `/registry/graphql`
   - `/candles/graphql`
   - RPC latency/error rate (Gnosis + Mainnet)
3. Define explicit SLA/SLO targets for top-3 critical dependencies (candles API, registry API, Gnosis RPC).
4. Split watchdog SLO aggregate into dependency-tagged health states to reduce ambiguity.

## T605 review packet snippets (Round 2)

### Direct snippet — dependency row template present in every dependency
```md
- **Owner:** ...
- **SLA expectation:** ...
- **Blast radius:** ...
- **Fallback path:** ...
- **Credential location class:** ...
- **Monitoring source:** ...
- **Health confidence:** **🟢/🟡/🔴 ...**
```

### Direct snippet — concrete dependency examples
```md
### 3) Checkpoint Candles GraphQL (`https://api.futarchy.fi/candles/graphql`)
- **Owner:** Shared `futarchy-charts` + `futarchy-subgraphs` ...
- **SLA expectation:** No formal SLA; practical expectation = near-real-time data availability ...
- **Blast radius:** Chart panels, market pricing, and derived analytics become stale/unusable.
- **Fallback path:** None confirmed for production ...
- **Credential location class:** Endpoint config + checkpoint env vars for upstream RPC and DB.
- **Monitoring source:** Watchdog SLO checks and incident stream (aggregate), no candles-specific synthetic check.
- **Health confidence:** **🔴 Red** ...

### 7) Analytics (GA4)
- **Owner:** Frontend/product, not explicitly assigned
- **SLA expectation:** Best-effort (non-blocking).
- **Blast radius:** Product analytics gaps only; no transaction/runtime correctness impact.
- **Fallback path:** None required for runtime correctness.
- **Credential location class:** Public frontend env (`NEXT_PUBLIC_GA_MEASUREMENT_ID`) and hosting env configuration.
- **Monitoring source:** None identified in watchdog/incident pipeline.
- **Health confidence:** **🟢 Green** ...
```

### Exact command outputs proving acceptance fields per dependency
```bash
$ rg -n '^### [0-9]+\)' docs/ops/futarchy-web-redo/meta0/prod-dependency-inventory.md
42:### 1) Supabase (project `nvhqdqtlsdboctqjcelq`)
54:### 2) Checkpoint Registry GraphQL (`https://api.futarchy.fi/registry/graphql`)
66:### 3) Checkpoint Candles GraphQL (`https://api.futarchy.fi/candles/graphql`)
78:### 4) Gnosis RPC providers (primary chain execution)
90:### 5) Ethereum Mainnet RPC providers (cross-chain candles/indexing)
102:### 6) Wallet auth stack (RainbowKit + Wagmi + WalletConnect relay + Safe app)
114:### 7) Analytics (GA4)
126:### 8) Checkpoint infra services (Dockerized indexers + Postgres 5434/5435)
138:### 9) Hosting/runtime platform (Next.js deployment target: Vercel/self-host)

$ python3 - <<'PY'
import re, pathlib
p=pathlib.Path('docs/ops/futarchy-web-redo/meta0/prod-dependency-inventory.md')
text=p.read_text()
blocks=[]
for m in re.finditer(r'^###\s+\d+\)\s+(.+?)\n(.*?)(?=^###\s+\d+\)|^---\n\n##|\Z)', text, flags=re.M|re.S):
    name=m.group(1).strip(); body=m.group(2)
    fields=['Owner:','SLA expectation:','Blast radius:','Fallback path:','Credential location class:','Monitoring source:','Health confidence:']
    ok=all(f in body for f in fields)
    print(f"- {name} => {'OK' if ok else 'MISSING'}")
PY
- Supabase (project `nvhqdqtlsdboctqjcelq`) => OK
- Checkpoint Registry GraphQL (`https://api.futarchy.fi/registry/graphql`) => OK
- Checkpoint Candles GraphQL (`https://api.futarchy.fi/candles/graphql`) => OK
- Gnosis RPC providers (primary chain execution) => OK
- Ethereum Mainnet RPC providers (cross-chain candles/indexing) => OK
- Wallet auth stack (RainbowKit + Wagmi + WalletConnect relay + Safe app) => OK
- Analytics (GA4) => OK
- Checkpoint infra services (Dockerized indexers + Postgres 5434/5435) => OK
- Hosting/runtime platform (Next.js deployment target: Vercel/self-host) => OK

$ rg -n 'Health confidence' docs/ops/futarchy-web-redo/meta0/prod-dependency-inventory.md
32:## Health confidence legend
51:- **Health confidence:** **🟡 Yellow** ...
63:- **Health confidence:** **🟡 Yellow** ...
75:- **Health confidence:** **🔴 Red** ...
87:- **Health confidence:** **🟡 Yellow** ...
99:- **Health confidence:** **🟡 Yellow**.
111:- **Health confidence:** **🟡 Yellow** ...
123:- **Health confidence:** **🟢 Green** ...
135:- **Health confidence:** **🟡 Yellow**.
147:- **Health confidence:** **🟡 Yellow** ...
```

