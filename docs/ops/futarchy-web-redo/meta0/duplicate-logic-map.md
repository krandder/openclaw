# WEBREDO-M0-06 — Duplicate Logic Map (`interface` vs `futarchy-web`)

Date: 2026-03-02  
Task: T609  
Parent: T595 (META-0)  
Status: Execution-ready

## Objective

Identify duplicated and diverged logic between `interface` and `futarchy-web`, quantify migration risk, and define a single-source-of-truth (SSoT) target per logic domain.

---

## 1) Comparison method

Compared `src/**` in both codebases by:

1. relative path overlap,
2. byte equality for common paths,
3. semantic review of high-risk domains:
   - pricing/data adapters,
   - tx orchestration,
   - contract config,
   - status/view-model computation,
   - formatting,
   - provider bootstrapping.

---

## 2) Quantitative overlap snapshot

Raw overlap:

- Common-path files: **412**
- Byte-identical common files: **374**
- Diverged common files: **38**
- `futarchy-web`-only files: **1564**
- `interface`-only files: **0**

Risk-focused (excluding vendored/noise paths):

- Common-path files: **368**
- Byte-identical common files: **330**
- Diverged common files: **38**
- `futarchy-web`-only files: **50**
- `interface`-only files: **0**

Interpretation:

- High common-path duplication remains (~90% identical among overlapping paths).
- Highest migration risk is concentrated in the **38 diverged common files** plus runtime-critical additive modules.

---

## 3) Per-domain comparison + classification + SSoT target

## 3.1 Wallet/provider bootstrapping

Representative files:

- `hooks/useMetaMask.js`
- `hooks/useChainValidation.js`
- `hooks/useSafeDetection.js`
- `providers/providers.jsx`
- `pages/_app.js`

Classification:

- **True duplicate**: wallet/chain hooks
- **Intentional divergence**: provider composition wrappers

Risk:

- Likelihood: Medium
- Impact: High
- Risk tier: **Medium-High**

SSoT target:

- `packages/web3-runtime` for connection + chain readiness + capability checks

## 3.2 Transaction orchestration (approve/sign/submit/confirm)

Representative files:

- `utils/uniswapSdk.js`
- `utils/waitForSafeTxReceipt.js`
- `hooks/useAllowance.js`
- `components/futarchyFi/marketPage/ConfirmSwapModal.jsx`
- `components/futarchyFi/marketPage/ShowcaseSwapComponent.jsx`

Classification:

- Core helpers are **true duplicates**
- UI wrappers are **unhealthy divergence** around the same transaction primitives

Risk:

- Likelihood: High
- Impact: Critical
- Risk tier: **High**

SSoT target:

- `packages/tx-orchestrator` with one lifecycle state machine and shared error mapping

## 3.3 Pricing/data adapters and subgraph ingestion

Representative files:

- `hooks/usePoolData.js`
- `config/markets.js`
- `adapters/subgraphConfigAdapter.js` (futarchy-web)
- `adapters/subgraphDataAdapter.js` (futarchy-web)
- `services/subgraphClient.js` (futarchy-web)

Classification:

- Adapter additions in `futarchy-web` are **intentional evolution**
- Overlapping hook/config drift is **unhealthy divergence**

Risk:

- Likelihood: High
- Impact: Critical
- Risk tier: **Critical**

SSoT target:

- `packages/market-data` with canonical endpoint, fallback, normalization contracts

## 3.4 Contract config / addresses / ABI surface

Representative files:

- `components/futarchyFi/marketPage/constants/contracts.js`
- `hooks/useContractConfig.js`

Classification:

- **Unhealthy divergence** (parallel runtime-critical contract metadata)

Risk:

- Likelihood: Medium
- Impact: Critical
- Risk tier: **Critical**

SSoT target:

- `packages/contracts-manifest` generated from deployment artifacts

## 3.5 Status computation + view-model transforms

Representative files:

- `components/futarchyFi/marketPage/MarketHistoryViewModel.jsx`
- `components/futarchyFi/marketPage/RecentTradesDataLayer.jsx`
- `components/futarchyFi/companyList/page/EventsHighlightDataTransformer.jsx`
- `components/futarchyFi/companyList/page/ResolvedEventsDataTransformer.jsx`

Classification:

- **Unhealthy divergence** in data interpretation and status semantics

Risk:

- Likelihood: High
- Impact: Medium-High
- Risk tier: **Medium-High**

SSoT target:

- `packages/view-models` for status derivation and display-ready transforms

## 3.6 Formatting utilities

Representative files:

- `utils/precisionFormatter.js`
- `utils/formatters.js`
- `utils/formatNumber.js`

Classification:

- Mostly **true duplicates**

Risk:

- Likelihood: Medium
- Impact: Medium
- Risk tier: **Medium**

SSoT target:

- `packages/formatting` shared by all apps

## 3.7 Subgraph refresh/reconciliation semantics

Representative files:

- `contexts/SubgraphRefreshContext.jsx` (futarchy-web)
- provider wiring in app bootstrap

Classification:

- **Intentional divergence**, but currently under-specified shared contract

Risk:

- Likelihood: High
- Impact: High
- Risk tier: **High**

SSoT target:

- shared reconciliation state contract/enums (`submitted`, `confirmed`, `indexing`, `reconciled`, `degraded`)

---

## 4) Migration risk ranking (highest first)

1. **Critical** — pricing/data adapter divergence
2. **Critical** — contract config/address/ABI drift
3. **High** — tx orchestration wrapper divergence
4. **High** — reconciliation/status contract mismatch
5. **Medium-High** — status/view-model transform drift
6. **Medium** — formatting duplicate maintenance

---

## 5) Duplicate vs intentional divergence summary

True duplicates (dedupe first):

- wallet/chain hooks
- tx helper primitives
- number/precision formatters

Intentional divergence (preserve, but formalize):

- adapter stack additions in `futarchy-web`
- refresh context and extended data services

Unhealthy divergence (eliminate):

- parallel tx wrapper logic
- diverged market data hooks/config
- contract manifest logic copied in app layer
- status/view-model drift across surfaces

---

## 6) Immediate quick wins

1. Freeze parallel edits in duplicated tx helpers; route through shared package extraction.
2. Replace app-local contract maps with generated manifest import.
3. Introduce shared tx/reconciliation state enums consumed by both apps.
4. Add CI guard requiring approved allowlist for same-path divergence.
5. Track each diverged domain with owner + SSoT cutover milestone.

---

## 7) Acceptance mapping (T609)

- **Per-logic-domain comparison with file references**
  - Covered in Section 3 with representative files per domain.

- **Classify true duplicates vs intentional divergence**
  - Covered in Sections 3 and 5.

- **Recommend single-source-of-truth target per domain**
  - Covered in Section 3 (SSoT target for each domain).
