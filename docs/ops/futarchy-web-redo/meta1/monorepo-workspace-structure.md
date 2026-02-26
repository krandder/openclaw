# T621 — Monorepo / Workspace Structure for Futarchy Web Redo

Date: 2026-02-26 UTC  
Parent: T596 (META-1)  
Source plan: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## Goal
Define the target multi-app workspace layout that supports:
- multiple deployable apps (`futarchy.ai`, `townhall`, `fao`, `markets`)
- shared platform packages (design, wallet, tx, data, telemetry)
- clear ownership boundaries and low-risk migration from current split repos

## Evidence inputs
- META plan (shared platform scope): `/tmp/futarchy-web-redo-epic-meta-tasks.md`
- Ownership baseline: `docs/ops/futarchy-web-redo/meta0/repo-ownership-map.md`
- Module strategy: `docs/ops/futarchy-web-redo/meta0/module-disposition-matrix.md`
- Dependency/NFR constraints:
  - `docs/ops/futarchy-web-redo/meta0/prod-dependency-inventory.md`
  - `docs/ops/futarchy-web-redo/meta0/non-functional-requirements.md`
- Scope freeze governance: `docs/ops/futarchy-web-redo/meta0/v1-v1_1-scope-freeze.md`

---

## 1) Target workspace topology

```text
futarchy-web-redo/
├─ apps/
│  ├─ landing/                  # futarchy.ai
│  ├─ townhall/                 # townhall.futarchy.ai
│  ├─ fao/                      # fao.futarchy.ai
│  ├─ markets/                  # markets.futarchy.ai
│  └─ admin-ops/                # optional protected ops surfaces (post-MVP)
│
├─ packages/
│  ├─ ui/                       # shared component library + design tokens
│  ├─ ui-theme/                 # token compiler/theme runtime
│  ├─ contracts-client/         # typed reads/writes for FAO + markets contracts
│  ├─ wallet/                   # wagmi/rainbowkit/safe connectors + chain policy
│  ├─ tx-engine/                # tx state machine, retry/cancel semantics, UX hooks
│  ├─ data-access/              # checkpoint/subgraph/supabase adapters
│  ├─ charts/                   # chart wrappers + formatting + timeseries transforms
│  ├─ telemetry/                # event schema + trace helpers + tx funnel hooks
│  ├─ feature-flags/            # staged rollout flags and evaluation
│  ├─ env-config/               # schema validation + runtime config loader
│  ├─ error-taxonomy/           # typed domain errors + user-facing mapping keys
│  ├─ test-utils/               # test harness/mocks/fixtures/contracts stubs
│  └─ auth-session/             # shared auth/session primitives for protected routes
│
├─ services/
│  ├─ data-gateway/             # optional API aggregation façade (post-MVP)
│  └─ simulation-worker/        # quote/sim worker (if split from apps)
│
├─ infra/
│  ├─ deploy/                   # deploy templates, env maps, canary config
│  ├─ monitors/                 # uptime/slo probes + alert route config
│  └─ runbooks/                 # rollback + incident playbooks
│
├─ tools/
│  ├─ scripts/                  # workspace automation scripts
│  ├─ ci/                       # CI templates for lint/test/build/release
│  └─ codemods/                 # migration codemods and path rewrites
│
├─ docs/
│  └─ ops/futarchy-web-redo/
│     ├─ meta0/
│     ├─ meta1/
│     └─ adr/
│
├─ package.json                 # workspace root
├─ pnpm-workspace.yaml          # or npm/yarn equivalent
├─ turbo.json                   # task graph cache (or nx.json equivalent)
└─ tsconfig.base.json
```

---

## 2) Explicit app/package boundaries

## Apps (deployable boundaries)

1. **apps/landing**
- Owns: routing hub content and subdomain navigation only
- Must not own: wallet/tx logic, contract calls

2. **apps/townhall**
- Owns: proposal lifecycle UX and governance operating flows
- Depends on: `ui`, `data-access`, `contracts-client`, `telemetry`, `feature-flags`

3. **apps/fao**
- Owns: treasury/sale/holdings/ragequit UX and transaction surfaces
- Depends on: `wallet`, `tx-engine`, `contracts-client`, `data-access`, `ui`, `telemetry`

4. **apps/markets**
- Owns: trading terminal UX and market discovery/detail flows
- Depends on: `wallet`, `tx-engine`, `contracts-client`, `data-access`, `charts`, `ui`, `telemetry`

## Shared packages (platform boundaries)

- `ui` and `ui-theme` are the only source for reusable UI primitives/tokens.
- `wallet` centralizes connector behavior; apps cannot define ad-hoc connector stacks.
- `tx-engine` centralizes tx state transitions and retry/failure semantics.
- `data-access` is the canonical place for registry/candles/supabase read adapters.
- `env-config` enforces runtime config schema for all apps and services.

Boundary guardrails:
- no app-to-app imports
- app code cannot import another app’s local utils
- all cross-app reuse must move into `packages/*`

---

## 3) Dependency graph (high-level)

```text
apps/landing  -> packages/ui, packages/telemetry, packages/feature-flags
apps/townhall -> packages/ui, packages/data-access, packages/contracts-client,
                 packages/telemetry, packages/env-config, packages/error-taxonomy
apps/fao      -> packages/ui, packages/wallet, packages/tx-engine,
                 packages/contracts-client, packages/data-access,
                 packages/telemetry, packages/env-config, packages/error-taxonomy
apps/markets  -> packages/ui, packages/wallet, packages/tx-engine,
                 packages/contracts-client, packages/data-access, packages/charts,
                 packages/telemetry, packages/env-config, packages/error-taxonomy

packages/tx-engine      -> packages/wallet, packages/contracts-client, packages/error-taxonomy
packages/charts         -> packages/data-access, packages/error-taxonomy
packages/data-access    -> packages/env-config, packages/error-taxonomy
packages/contracts-client -> packages/env-config, packages/error-taxonomy
```

Graph constraints:
- `ui` cannot depend on domain packages (`contracts-client`, `data-access`)
- `wallet` cannot depend on app-specific state/store
- `data-access` cannot depend on `charts` (one-way only)

---

## 4) Ownership model

Use boundary ownership (not only repo ownership):

- **Platform/UI pod**: `packages/ui`, `packages/ui-theme`, `packages/feature-flags`
- **Wallet/Tx pod**: `packages/wallet`, `packages/tx-engine`
- **Data pod**: `packages/data-access`, `packages/charts`
- **Contracts pod**: `packages/contracts-client`
- **Observability pod**: `packages/telemetry`, monitoring config in `infra/monitors`
- **Surface pods**:
  - Landing pod: `apps/landing`
  - Townhall pod: `apps/townhall`
  - FAO pod: `apps/fao`
  - Markets pod: `apps/markets`

Required for each boundary:
- Primary owner
- Backup owner
- release approver
- on-call escalation mapping for critical boundaries

---

## 5) Migration path from current repos

Current source repos (from META-0):
- `futarchy-web`
- `interface`
- `fao_interface`
- `futarchy-charts`
- `futarchy-subgraphs`
- `futarchy-orchestrator`
- `FAO`

## Migration phases

### Phase M1 — Workspace bootstrap
- initialize root workspace tooling (package manager + task graph + shared tsconfig)
- scaffold `apps/*` + `packages/*`
- wire lint/test/build tasks with empty package baselines

### Phase M2 — Shared package extraction
- extract shared UI from `futarchy-web` into `packages/ui`
- extract wallet/tx logic into `packages/wallet` + `packages/tx-engine`
- extract data adapters into `packages/data-access`

### Phase M3 — App split
- map routes/features into `apps/markets`, `apps/townhall`, `apps/fao`, `apps/landing`
- remove dead-end route debt while porting (tracked in META-0 route audit)

### Phase M4 — Legacy repo drain-down
- put `interface` into maintenance-only state
- migrate remaining correctness fixes into workspace modules
- cut over deploy pipelines per app

### Phase M5 — Post-cutover stabilization
- enforce workspace import boundaries in CI
- deprecate legacy paths and update docs/runbooks

---

## 6) Rollback notes (migration safety)

Rollback strategy is per-phase, not all-or-nothing:

- **M1 rollback**: revert workspace bootstrap commit(s); no user-facing impact.
- **M2 rollback**: restore pre-extraction package paths while keeping copied shared code in branch only.
- **M3 rollback**: keep legacy deployable apps as active fallback until each new app passes canary gates.
- **M4 rollback**: DNS/traffic revert to legacy app endpoints if new app fails MVP gate.

Hard safety rule:
- Do not retire legacy deploy target for any surface until new surface passes:
  - MVP acceptance criteria
  - NFR baseline gates
  - rollback drill validation

---

## 7) Acceptance check for T621

- Explicit package/app boundaries: **Yes** (sections 1–2)
- Dependency graph + ownership model: **Yes** (sections 3–4)
- Migration path + rollback notes: **Yes** (sections 5–6)
