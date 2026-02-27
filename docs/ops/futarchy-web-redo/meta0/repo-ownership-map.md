# T604 — Futarchy Repo Ownership Map (META-0)

Date: 2026-02-26  
Source plan: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## Scope coverage check

The source plan lists **7 active repos**. This audit covers all 7:

- `futarchy-fi/FAO`
- `futarchy-fi/interface`
- `futarchy-fi/futarchy-web`
- `futarchy-fi/fao_interface`
- `futarchy-fi/futarchy-charts`
- `futarchy-fi/futarchy-subgraphs`
- `futarchy-fi/futarchy-orchestrator`

## Ownership boundary map

- **Frontend:** `interface`, `futarchy-web`, `fao_interface`
- **Contracts:** `FAO`, `futarchy-orchestrator` (deployment/control-plane for contract stack)
- **Data:** `futarchy-charts`, `futarchy-subgraphs`
- **Infra/control-plane:** `futarchy-charts`, `futarchy-subgraphs`, `futarchy-orchestrator`

## Repo inventory

### 1) `futarchy-fi/FAO`
- **Purpose:** FAO smart contracts (token, sale/treasury/ragequit, liquidity manager, proposal source).
- **Runtime criticality:** **High**
- **Current maintainer/owner signal:** Org owner `futarchy-fi`; active maintainer signal from latest commit: **Kelvin Santos**.
- **Deployment coupling:** Upstream contract dependency for `fao.futarchy.ai`, `townhall.futarchy.ai`, `markets.futarchy.ai`; deployed/configured with orchestrator workflows.
- **Migration relevance:** **Critical** (contract compatibility gates all app migration).
- **Ownership gap:** **Yes** (no CODEOWNERS/MAINTAINERS file).

### 2) `futarchy-fi/interface`
- **Purpose:** Legacy/public market frontend lineage (current `app.futarchy.fi` ecosystem).
- **Runtime criticality:** **High** (currently live-user facing surface).
- **Current maintainer/owner signal:** Org owner `futarchy-fi`; active maintainer signal: **yohan**.
- **Deployment coupling:** Coupled to charts + indexers + contract addresses for runtime correctness.
- **Migration relevance:** **High** (legacy behavior/backlog import into Markets redo).
- **Ownership gap:** **Yes**.

### 3) `futarchy-fi/futarchy-web`
- **Purpose:** Current app lineage and main product backlog track for market/governance UX.
- **Runtime criticality:** **High**
- **Current maintainer/owner signal:** Org owner `futarchy-fi`; active maintainer signal: **nicscl**.
- **Deployment coupling:** Coupled to charts/indexers/contracts, and currently tied to production market UX.
- **Migration relevance:** **Critical** (contains unresolved carry-over items for META-2/META-4).
- **Ownership gap:** **Yes**.

### 4) `futarchy-fi/fao_interface`
- **Purpose:** FAO-specific Next.js app candidate for `fao.futarchy.ai`.
- **Runtime criticality:** **Medium** (not yet confirmed as canonical production surface).
- **Current maintainer/owner signal:** Org owner `futarchy-fi`; active maintainer signal: **Yohan Farias**.
- **Deployment coupling:** Coupled to FAO contracts + indexed data for sale/treasury UX.
- **Migration relevance:** **High** (expected destination app for FAO subdomain).
- **Ownership gap:** **Yes**.

### 5) `futarchy-fi/futarchy-charts`
- **Purpose:** Data API/library for market data, candles, resolver, cache/warmer.
- **Runtime criticality:** **High**
- **Current maintainer/owner signal:** Org owner `futarchy-fi`; active maintainer signal: **nicscl**.
- **Deployment coupling:** Hard dependency on checkpoint/subgraph endpoints; consumed by market-facing frontends.
- **Migration relevance:** **Critical** (core to latency/correctness goals in META-4 and META-6).
- **Ownership gap:** **Yes**.

### 6) `futarchy-fi/futarchy-subgraphs`
- **Purpose:** Indexing backbone (checkpoint services for registry + candles/subgraph data).
- **Runtime criticality:** **High**
- **Current maintainer/owner signal:** Org owner `futarchy-fi`; active maintainer signal: **arthy-lima-developer**.
- **Deployment coupling:** Feeds charts and all app surfaces with proposal/market metadata and candle data.
- **Migration relevance:** **Critical**.
- **Ownership gap:** **Yes**.

### 7) `futarchy-fi/futarchy-orchestrator`
- **Purpose:** Deployment/config orchestration for futarchy factory/aggregator stack and canonical address management.
- **Runtime criticality:** **Medium** (control-plane critical; not user request path).
- **Current maintainer/owner signal:** Org owner `futarchy-fi`; active maintainer signal: **krandder**.
- **Deployment coupling:** Direct coupling to contracts and all target app environments via deploy-time configuration.
- **Migration relevance:** **High**.
- **Ownership gap:** **Yes**.

## Cross-repo ownership risks (from unknown ownership)

1. **No formal ownership metadata on any audited repo**
   - Risk: unclear incident/deploy accountability.
   - Mitigation: require `CODEOWNERS` + maintainer fallback per repo before META-0 exit.

2. **Frontend overlap (`interface` vs `futarchy-web` vs `fao_interface`)**
   - Risk: duplicated implementation and conflicting migration decisions.
   - Mitigation: designate canonical repo per subdomain + explicit deprecation timeline.

3. **Data-plane critical repos without named on-call DRI**
   - Risk: slower incident response for indexer/data outages.
   - Mitigation: publish DRI/backup + runbook links in `futarchy-charts` and `futarchy-subgraphs`.

## Proposed ownership operating model (migration-safe)

- **Contracts owner pod:** `FAO` + deploy approver from `futarchy-orchestrator`
- **Markets frontend pod:** `futarchy-web` (canonical), `interface` as legacy drain-down path
- **FAO frontend pod:** `fao_interface` + contract liaison from `FAO`
- **Data plane pod:** `futarchy-charts` + `futarchy-subgraphs` with shared on-call
- **Control-plane pod:** `futarchy-orchestrator` as release gate keeper

## Evidence basis

Owner signals are derived from:
- latest commit author in each audited repo,
- repository remote (`futarchy-fi/*`),
- runtime/dependency context from local repo docs and source plan.

Machine-readable appendix: `docs/ops/futarchy-web-redo/meta0/repo-ownership-map.json`

## T604 review packet snippets (Round 2)

### Direct snippet — Markdown coverage + ownership gaps
```md
## Scope coverage check
The source plan lists 7 active repos. This audit covers all 7:
- futarchy-fi/FAO
- futarchy-fi/interface
- futarchy-fi/futarchy-web
- futarchy-fi/fao_interface
- futarchy-fi/futarchy-charts
- futarchy-fi/futarchy-subgraphs
- futarchy-fi/futarchy-orchestrator

## Cross-repo ownership risks (from unknown ownership)
1. No formal ownership metadata on any audited repo
2. Frontend overlap (interface vs futarchy-web vs fao_interface)
3. Data-plane critical repos without named on-call DRI
```

### Direct snippet — JSON schema intent
```json
{
  "repos": [
    {
      "repo": "futarchy-fi/FAO",
      "purpose": "...",
      "runtimeCriticality": "high",
      "currentOwner": {"org": "futarchy-fi", "maintainer": "Kelvin Santos"},
      "deploymentCoupling": {"coupledTo": ["fao.futarchy.ai", "townhall.futarchy.ai", "markets.futarchy.ai"]},
      "migrationRelevance": "critical",
      "ownershipGap": true
    }
  ],
  "programRisks": [
    {"id": "OWN-001", "risk": "...", "mitigation": "..."}
  ]
}
```

### Exact command outputs used for verification
```bash
$ jq -r '.repos | length' docs/ops/futarchy-web-redo/meta0/repo-ownership-map.json
7

$ jq -r '.meta.scope[]' docs/ops/futarchy-web-redo/meta0/repo-ownership-map.json
futarchy-fi/FAO
futarchy-fi/interface
futarchy-fi/futarchy-web
futarchy-fi/fao_interface
futarchy-fi/futarchy-charts
futarchy-fi/futarchy-subgraphs
futarchy-fi/futarchy-orchestrator

$ jq -r '.repos[] | "\(.repo)|criticality=\(.runtimeCriticality)|ownerGap=\(.ownershipGap)"' docs/ops/futarchy-web-redo/meta0/repo-ownership-map.json
futarchy-fi/FAO|criticality=high|ownerGap=true
futarchy-fi/interface|criticality=high|ownerGap=true
futarchy-fi/futarchy-web|criticality=high|ownerGap=true
futarchy-fi/fao_interface|criticality=medium|ownerGap=true
futarchy-fi/futarchy-charts|criticality=high|ownerGap=true
futarchy-fi/futarchy-subgraphs|criticality=high|ownerGap=true
futarchy-fi/futarchy-orchestrator|criticality=medium|ownerGap=true

$ jq -r '.programRisks[] | "\(.id): \(.risk) -> \(.mitigation)"' docs/ops/futarchy-web-redo/meta0/repo-ownership-map.json
OWN-001: All seven repos lack explicit ownership metadata (CODEOWNERS/MAINTAINERS). -> Adopt org-wide owner manifest standard before META-0 scope freeze exit.
OWN-002: Dual-frontend overlap (interface + futarchy-web + fao_interface) risks duplicated or conflicting migration work. -> Freeze canonical frontend per target subdomain and map deprecation timeline.
OWN-003: Data-plane repos are runtime critical but have no named on-call owner. -> Assign data-plane DRI + backup and publish on-call/runbook links in repo docs.
```

