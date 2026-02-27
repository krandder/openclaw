# T621 — Multi-App Monorepo / Workspace Structure (Target State)

Date: 2026-02-27 UTC  
Parent: T596 (META-1)  
Source plan: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## Objective
Define the target repository/workspace structure for Futarchy Web Redo with:
- clear app and package boundaries
- explicit dependency graph and ownership model
- staged migration from current repos, including rollback safety at each phase

---

## Design principles
- **App isolation:** each deployable app owns product surface code only.
- **Package centralization:** all reusable domain logic lives in `packages/*`.
- **No cross-app imports:** `apps/*` may not import from another `apps/*`.
- **Boundary governance:** each app/package has primary + backup owner and release approver.
- **Migration safety:** cutover is incremental, with preserved legacy fallback until new surface passes gates.

---

## Target workspace topology

```text
futarchy-web-redo/
├─ apps/
│  ├─ landing/                  # futarchy.ai
│  ├─ markets/                  # markets.futarchy.ai
│  ├─ townhall/                 # townhall.futarchy.ai
│  ├─ fao/                      # fao.futarchy.ai
│  └─ admin-ops/                # protected internal controls (optional in v1, default disabled)
│
├─ packages/
│  ├─ ui/                       # shared components (buttons, forms, layout primitives)
│  ├─ ui-tokens/                # design tokens + theme contracts
│  ├─ wallet/                   # wallet connectors, chain policy, Safe-aware adapters
│  ├─ tx-engine/                # submit/confirm/fail/retry state machine
│  ├─ contracts-client/         # typed contract reads/writes for all surfaces
│  ├─ data-access/              # checkpoint/subgraph/rpc adapters + fallback chain
│  ├─ charts/                   # chart adapters, transforms, formatting
│  ├─ telemetry/                # event taxonomy + tracing + tx funnels
│  ├─ feature-flags/            # runtime rollout gates
│  ├─ env-config/               # validated env/runtime config loader
│  ├─ error-taxonomy/           # domain error codes + user-facing mapping keys
│  ├─ auth-session/             # shared auth/session primitives for protected routes
│  └─ test-utils/               # fixtures, mocks, integration helpers
│
├─ services/
│  ├─ data-gateway/             # optional read aggregation API (post-v1 default)
│  └─ simulation-worker/        # quote/simulation worker if externalized
│
├─ infra/
│  ├─ deploy/                   # per-app deploy templates + env maps + canary config
│  ├─ monitoring/               # uptime/SLI/SLO probes + alert routes
│  └─ runbooks/                 # incident and rollback runbooks
│
├─ tools/
│  ├─ ci/                       # pipeline templates
│  ├─ scripts/                  # local automation + migration helpers
│  └─ codemods/                 # import/path rewrite helpers for migration
│
├─ docs/
│  └─ ops/futarchy-web-redo/
│     ├─ meta0/
│     ├─ meta1/
│     └─ adr/
│
├─ package.json
├─ pnpm-workspace.yaml
├─ turbo.json
└─ tsconfig.base.json
```

---

## Explicit app/package boundaries

## Apps (deployable boundaries)

- `apps/landing`
  - Owns: destination routing, narrative, status badges, trust/info links.
  - Must not own: direct wallet signing, raw contract orchestration.

- `apps/markets`
  - Owns: market list/detail/trade user flows.
  - Must consume: `wallet`, `tx-engine`, `contracts-client`, `data-access`, `charts`, `telemetry`, `error-taxonomy`.

- `apps/townhall`
  - Owns: governance lifecycle UX, proposal visibility, evaluation status paths.
  - Must consume: `contracts-client`, `data-access`, `ui`, `telemetry`, `feature-flags`.

- `apps/fao`
  - Owns: FAO sale/holdings/treasury participation UX.
  - Must consume: `wallet`, `tx-engine`, `contracts-client`, `data-access`, `telemetry`.

- `apps/admin-ops` (if enabled)
  - Owns: protected operational controls and diagnostics only.
  - Must not contain consumer-facing features.

## Shared package boundaries

- `ui` + `ui-tokens` = only canonical reusable UI/token source.
- `wallet` = only wallet connector and chain-policy implementation source.
- `tx-engine` = only transaction lifecycle/state machine source.
- `contracts-client` = only contract ABI/client wrappers source.
- `data-access` = only source for endpoint fallback, stale-data handling, and data normalization.
- `error-taxonomy` = only source for error code + UX mapping keys.

Enforcement rules:
- no app-to-app import paths
- no package may import from any app
- `ui` cannot depend on chain/domain packages
- `data-access` cannot depend on `charts` (one-way dependency)

---

## Dependency graph (logical)

```text
apps/landing
  -> packages/ui
  -> packages/telemetry
  -> packages/feature-flags
  -> packages/env-config

apps/markets
  -> packages/ui
  -> packages/wallet
  -> packages/tx-engine
  -> packages/contracts-client
  -> packages/data-access
  -> packages/charts
  -> packages/error-taxonomy
  -> packages/telemetry
  -> packages/env-config

apps/townhall
  -> packages/ui
  -> packages/contracts-client
  -> packages/data-access
  -> packages/error-taxonomy
  -> packages/telemetry
  -> packages/feature-flags
  -> packages/env-config

apps/fao
  -> packages/ui
  -> packages/wallet
  -> packages/tx-engine
  -> packages/contracts-client
  -> packages/data-access
  -> packages/error-taxonomy
  -> packages/telemetry
  -> packages/env-config

packages/tx-engine
  -> packages/wallet
  -> packages/contracts-client
  -> packages/error-taxonomy

packages/charts
  -> packages/data-access
  -> packages/error-taxonomy

packages/contracts-client
  -> packages/env-config
  -> packages/error-taxonomy

packages/data-access
  -> packages/env-config
  -> packages/error-taxonomy
```

---

## Ownership model

Boundary ownership uses pod-style accountability.

- Platform UI pod
  - Owns: `packages/ui`, `packages/ui-tokens`, `packages/feature-flags`
- Wallet/Execution pod
  - Owns: `packages/wallet`, `packages/tx-engine`
- Protocol Integration pod
  - Owns: `packages/contracts-client`
- Data/Chart pod
  - Owns: `packages/data-access`, `packages/charts`
- Reliability/Observability pod
  - Owns: `packages/telemetry`, `infra/monitoring`, reliability runbooks
- App surface pods
  - Landing pod: `apps/landing`
  - Markets pod: `apps/markets`
  - Townhall pod: `apps/townhall`
  - FAO pod: `apps/fao`

Required metadata per boundary:
- primary owner
- backup owner
- release approver
- incident escalation route

Governance rule:
- package breaking changes require approval from all downstream app owners impacted by the change.

---

## Migration path from current repos

Current source repos mapped in META-0:
- `futarchy-web`
- `interface`
- `fao_interface`
- `futarchy-charts`
- `futarchy-subgraphs`
- `futarchy-orchestrator`
- `FAO`

## Phase M0 — Preparation
- lock migration inventory (routes, modules, unresolved issue backlog)
- define canonical package names and import policy
- set feature-flag strategy for dual-run migration windows

## Phase M1 — Workspace bootstrap
- initialize monorepo tooling (`pnpm-workspace`, `turbo`, base tsconfig)
- scaffold all target `apps/*` and `packages/*`
- wire root CI tasks (lint/test/build/typecheck)

## Phase M2 — Shared package extraction
- extract reusable UI into `packages/ui` and tokens into `packages/ui-tokens`
- extract wallet + tx lifecycle into `packages/wallet` and `packages/tx-engine`
- extract contract + data adapters into `packages/contracts-client` and `packages/data-access`
- add contract/data mocks into `packages/test-utils`

## Phase M3 — Surface split
- route and feature split into `apps/markets`, `apps/townhall`, `apps/fao`, `apps/landing`
- enforce no-cross-app-import CI rule
- keep legacy apps available behind traffic controls

## Phase M4 — Dual-run and cutover
- run canary traffic to new surfaces
- compare core metrics (error rate, tx completion, stale-data incidents)
- cut over one surface at a time with rollback trigger thresholds

## Phase M5 — Legacy drain-down
- set legacy repos to maintenance-only
- archive superseded paths after rollback window closes
- finalize runbooks and ownership registry in the new workspace

---

## Rollback notes (migration safety)

Rollback is phase-scoped, never all-or-nothing:

- M1 rollback
  - revert bootstrap commits; no production traffic impact.

- M2 rollback
  - restore pre-extraction import paths; keep extracted package work in branch only.

- M3 rollback
  - route traffic back to legacy app for impacted surface while keeping other migrated surfaces live.

- M4 rollback
  - DNS/ingress flip per subdomain back to legacy endpoint; preserve db/index compatibility.

- M5 rollback
  - if post-cutover severe defect appears, reopen legacy maintenance deployment from tagged release.

Hard safety rules:
- do not retire any legacy deploy target before new surface passes acceptance + NFR + rollback drill.
- keep rollback-ready deploy artifact for legacy and new surface throughout cutover window.

---

## Acceptance mapping for T621
- explicit package/app boundaries: **satisfied** (Topology + Boundaries sections)
- dependency graph and ownership model: **satisfied** (Dependency graph + Ownership model sections)
- migration path and rollback notes: **satisfied** (Migration path + Rollback notes sections)
