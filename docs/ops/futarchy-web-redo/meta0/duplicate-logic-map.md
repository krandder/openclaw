# WEBREDO-M0-06 — Duplicate Logic Map (`interface` vs `futarchy-web`)

## Scope

Compared frontend source trees:

- `interface`: `/home/ubuntu/repos/futarchy-fi/interface/src`
- `futarchy-web`: `/home/ubuntu/repos/futarchy-fi/futarchy-web/src`

Method:

1. Relative-path file matching across both `src/` trees.
2. Byte-level equality check for matched files.
3. Semantic review of high-risk domains (pricing/data adapters, tx orchestration, formatting/status logic, contract config, provider wiring).
4. Excluded generated/vendor noise (`node_modules`, `.next`).

---

## Quantitative snapshot

Raw overlap snapshot (`src/**` vs `src/**`):

- Common-path files: **412**
- Byte-identical common files: **374**
- Diverged common files: **38**
- Files only in `futarchy-web/src`: **1564**
- Files only in `interface/src`: **0**

Risk-focused snapshot (excluding vendored/noise paths under `futarchy-web/src/futarchyJS/**`, `node_modules/**`, and editor swap artifacts):

- Common-path files: **368**
- Byte-identical common files: **330**
- Diverged common files: **38**
- Files only in `futarchy-web/src`: **50**
- Files only in `interface/src`: **0**

Interpretation:

- Shared-path duplication remains high in both views (~90.8% raw identical in common paths; ~89.6% in the filtered migration view).
- The large raw additive count is dominated by vendored/tooling payloads under `futarchyJS`; migration-risk-relevant additive logic is the filtered **49-file** surface.
- Migration risk is split between (a) drift in overlapping high-risk files and (b) deciding which additive `futarchy-web` capabilities become shared platform primitives.

---

## Per-domain comparison + classification

## 1) Wallet/provider bootstrapping

**True duplicate (same logic):**

- `hooks/useMetaMask.js`
- `hooks/useChainValidation.js`
- `hooks/useSafeDetection.js`

**Intentional divergence:**

- `providers/providers.jsx`
  - `futarchy-web` adds subgraph refresh context wiring.
- `pages/_app.js`
  - diverged composition around app-level providers and runtime wrappers.

**Risk quantification:**

- Likelihood: **Medium**
- Impact: **High** (provider-order bugs are subtle and cross-cut all pages)
- Domain risk: **Medium-High**

**SSoT target:**

- Shared `web3-runtime` package for provider stack + chain/wallet bootstrap.
- App-level composition should be declarative and minimal (feature flags only).

---

## 2) Transaction orchestration (approval/sign/submit/reconcile)

**True duplicate core helpers:**

- `utils/uniswapSdk.js`
- `utils/waitForSafeTxReceipt.js`
- `hooks/useAllowance.js`
- `hooks/useSwapNativeToCurrency.js`
- `hooks/useFutarchy.js`

**Diverged wrappers / flow surface:**

- `components/futarchyFi/marketPage/ConfirmSwapModal.jsx`
- `components/futarchyFi/marketPage/ShowcaseSwapComponent.jsx`
- `components/futarchyFi/marketPage/MarketPageShowcase.jsx`
- `components/futarchyFi/marketPage/collateralModal/CollateralModal.jsx`

**Classification:**

- **Unhealthy divergence** (same core tx primitives, separate wrapper logic and UI-state branching).

**Risk quantification:**

- Likelihood: **High**
- Impact: **Critical** (misaligned approval/retry/reconcile behavior can cause broken trades/UX regressions)
- Domain risk: **High**

**SSoT target:**

- Shared `tx-orchestrator` package (state machine + typed lifecycle events).
- UI components consume orchestrator state only; no per-app bespoke tx branches.

---

## 3) Pricing + market data adapters/subgraph ingestion

**Mostly duplicated utility baseline:**

- `utils/uniswapV3Helper.js`
- `utils/sushiswapV3Helper.js`
- `utils/getAlgebraPoolPrice.js`

**Intentional additive architecture in `futarchy-web`:**

- `adapters/subgraphConfigAdapter.js`
- `adapters/subgraphDataAdapter.js`
- `adapters/registryAdapter.js`
- `services/subgraphClient.js`
- `config/subgraphEndpoints.js`
- `config/featureFlags.js`
- `utils/SubgraphPoolFetcher.js`
- `utils/SubgraphBulkPriceFetcher.js`
- `utils/subgraphTradesClient.js`

**Diverged overlap:**

- `hooks/usePoolData.js`
- `config/markets.js`

**Classification:**

- **Mixed**:
  - adapter additions are **intentional divergence** (forward evolution),
  - overlapping hooks/config divergence is **unhealthy** until unified.

**Risk quantification:**

- Likelihood: **High**
- Impact: **Critical** (price/feed inconsistency directly affects trade decisions)
- Domain risk: **Critical**

**SSoT target:**

- Shared `market-data` package (endpoint routing, fallback chain, normalization).
- Promote `futarchy-web` adapter model as baseline, but remove app-local copies.

---

## 4) Contract registry / addresses / ABI surface

**Diverged overlap:**

- `components/futarchyFi/marketPage/constants/contracts.js`
- `hooks/useContractConfig.js`

**Classification:**

- **Unhealthy divergence** (runtime-critical constants maintained in parallel).

**Risk quantification:**

- Likelihood: **Medium**
- Impact: **Critical** (wrong address/ABI = runtime reverts, failed execution paths)
- Domain risk: **Critical**

**SSoT target:**

- Generated contracts manifest package (`contracts-manifest`) from deployment outputs.
- No handwritten duplicate contract maps inside app components.

---

## 5) Formatting + status computation + presentation transforms

**True duplicate utilities:**

- `utils/precisionFormatter.js`
- `utils/formatters.js`
- `utils/formatNumber.js`

**Diverged status/presentation logic:**

- `components/futarchyFi/marketPage/page/Formatter.jsx`
- `components/futarchyFi/marketPage/MarketHistoryViewModel.jsx`
- `components/futarchyFi/marketPage/RecentTradesDataLayer.jsx`
- `components/futarchyFi/companyList/page/EventsHighlightDataTransformer.jsx`
- `components/futarchyFi/companyList/page/ResolvedEventsDataTransformer.jsx`
- `components/futarchyFi/proposalsList/page/proposalsPage/ProposalsPage.jsx`

**Classification:**

- **Unhealthy divergence** where data-to-UI interpretation differs between apps.

**Risk quantification:**

- Likelihood: **High**
- Impact: **Medium-High** (user-visible discrepancy, trust erosion, support burden)
- Domain risk: **Medium-High**

**SSoT target:**

- Shared `view-models` package with pure formatting/status derivation functions.
- Keep app-specific styling/layout only in app layer.

---

## 6) Subgraph refresh/reconciliation semantics

**Intentional divergence:**

- `contexts/SubgraphRefreshContext.jsx` (only in `futarchy-web`)
- `providers/providers.jsx` and `pages/_app.js` reflect this integration.

**Classification:**

- **Intentional divergence**, but currently under-specified contract.

**Risk quantification:**

- Likelihood: **High**
- Impact: **High** (same tx appears reconciled in one app and stale in another)
- Domain risk: **High**

**SSoT target:**

- Shared reconciliation contract/state enum (`submitted`, `confirmed`, `indexing`, `reconciled`, `degraded`).
- One refresh coordinator module consumed by both apps.

---

## 7) Additive product scaffolding only in `futarchy-web`

Representative files:

- Debug/admin flows: `components/debug/*`
- Proposal/org aggregators: `hooks/useAggregatorCompanies.js`, `hooks/useAggregatorProposals.js`, `hooks/useOrganization.js`, `hooks/useSearchProposals.js`
- Spot-price stack: `spotPriceUtils/*`, `hooks/useExternalSpotPrice.js`
- Extra data client: `services/subgraphClient.js`, `hooks/useSubgraphData.js`

**Classification:**

- **Intentional additive divergence** (not duplicate debt by itself).

**Risk quantification:**

- Likelihood: **Medium**
- Impact: **Medium-High** (feature parity confusion during migration)
- Domain risk: **Medium**

**SSoT target:**

- Maintain explicit feature-parity matrix for migration.
- Promote reusable parts into shared packages; keep intentionally app-local features documented.

---

## Overall risk ranking (migration)

1. **Critical** — Pricing/data adapter divergence (`hooks/usePoolData.js`, `adapters/*`, `config/subgraphEndpoints.js`)
2. **Critical** — Contract constants/ABI drift (`constants/contracts.js`, `hooks/useContractConfig.js`)
3. **High** — Tx orchestration wrapper divergence (`ConfirmSwapModal`, `ShowcaseSwapComponent`, `MarketPageShowcase`)
4. **High** — Reconciliation context mismatch (`SubgraphRefreshContext`, provider wiring)
5. **Medium-High** — Formatting/status derivation drift (`Formatter.jsx`, view-model/data-transformer files)
6. **Medium** — Additive feature-only divergence (debug/aggregator/spot tooling)

---

## Duplicate vs intentional divergence summary

**True duplicates to dedupe first (high leverage):**

- Wallet hooks + chain validation hooks.
- Tx utility primitives (`uniswapSdk`, receipt waiting, allowance/swap helper hooks).
- Number/precision formatter utilities.

**Intentional divergence to preserve (but formalize):**

- New adapter stack, refresh context, spot/aggregator capabilities in `futarchy-web`.

**Unhealthy divergence to eliminate:**

- Parallel tx-flow wrappers around same primitives.
- Diverged market data hooks/config paths.
- Contract manifest/ABI/address logic duplicated in app code.

---

## Recommended single source of truth per domain

- Wallet + provider runtime: **`packages/web3-runtime`**
- Tx lifecycle/orchestration: **`packages/tx-orchestrator`**
- Market/pricing/subgraph adapters: **`packages/market-data`** (based on current `futarchy-web` adapter direction)
- Contract addresses + ABIs: **`packages/contracts-manifest`** (generated, versioned)
- Formatting + status derivation: **`packages/view-models`**
- Feature flags and additive product behavior: app-layer config + explicit parity matrix

---

## Immediate low-effort / high-impact actions

1. Freeze edits to duplicate tx helper files in app roots; route changes through shared package extraction branch.
2. Replace app-local contract constants with one generated manifest import.
3. Standardize reconciliation statuses and use one shared enum across both apps.
4. Add CI guard: fail on same-path dual edits unless file is in approved divergence allowlist.
5. Add migration tracking table linking each diverged domain to an owner + deadline for SSoT cutover.
