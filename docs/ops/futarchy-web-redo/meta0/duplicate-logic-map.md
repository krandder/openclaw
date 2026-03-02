# WEBREDO-M0-06 — Duplicate Logic Map (`interface` vs `futarchy-web`)

Date: 2026-03-02  
Task: T609  
Parent: T595 (META-0)

## Objective

Identify duplicated and diverged logic between `interface` and `futarchy-web`, classify each domain as **true duplicate** vs **intentional divergence** vs **unhealthy divergence**, and recommend a single-source-of-truth (SSoT) target with migration risk scoring.

---

## 1) Method and comparison baseline

Comparison root:

- `/home/ubuntu/repos/futarchy-fi/interface/src`
- `/home/ubuntu/repos/futarchy-fi/futarchy-web/src`

Method:

1. same-path overlap count
2. byte-identical vs diverged same-path files
3. semantic review of runtime-critical domains (pricing/data, tx flow, config, status, formatting, wallet/provider)
4. risk scoring per domain

Raw overlap snapshot:

- same-path files: **412**
- byte-identical: **373**
- diverged same-path: **39**
- `interface`-only: **0**
- `futarchy-web`-only: **1564**

Interpretation: `futarchy-web` is an additive fork with high inherited duplication; migration risk is concentrated in a small set of diverged runtime-critical files.

---

## 2) Domain-by-domain comparison (with file references)

## 2.1 Wallet/provider bootstrap

File references:

- true duplicates:
  - `interface/src/hooks/useMetaMask.js`
  - `futarchy-web/src/hooks/useMetaMask.js`
  - `interface/src/hooks/useChainValidation.js`
  - `futarchy-web/src/hooks/useChainValidation.js`
  - `interface/src/hooks/useSafeDetection.js`
  - `futarchy-web/src/hooks/useSafeDetection.js`
- diverged wrapper:
  - `interface/src/providers/providers.jsx`
  - `futarchy-web/src/providers/providers.jsx`
  - `interface/src/pages/_app.js`
  - `futarchy-web/src/pages/_app.js`

Classification:

- hooks: **true duplicate**
- provider composition: **intentional divergence** (futarchy-web adds `SubgraphRefreshProvider` wiring)

SSoT target:

- `packages/web3-runtime` for connector/chain-readiness hooks
- app-local wrapper kept thin for provider composition only

---

## 2.2 Transaction orchestration (approval/sign/submit/confirm)

File references:

- true duplicates:
  - `interface/src/utils/uniswapSdk.js`
  - `futarchy-web/src/utils/uniswapSdk.js`
  - `interface/src/utils/waitForSafeTxReceipt.js`
  - `futarchy-web/src/utils/waitForSafeTxReceipt.js`
- diverged orchestration surfaces:
  - `interface/src/components/futarchyFi/marketPage/ConfirmSwapModal.jsx`
  - `futarchy-web/src/components/futarchyFi/marketPage/ConfirmSwapModal.jsx`
  - `interface/src/components/futarchyFi/marketPage/ShowcaseSwapComponent.jsx`
  - `futarchy-web/src/components/futarchyFi/marketPage/ShowcaseSwapComponent.jsx`
  - `interface/src/components/futarchyFi/marketPage/MarketBalancePanel.jsx`
  - `futarchy-web/src/components/futarchyFi/marketPage/MarketBalancePanel.jsx`

Classification:

- SDK-level tx primitives: **true duplicate**
- modal/page wrappers around tx state: **unhealthy divergence**

SSoT target:

- `packages/tx-orchestrator` (shared tx lifecycle state machine + error mapping)
- UI components consume shared state, no embedded bespoke tx step logic

---

## 2.3 Pricing/data adapters

File references:

- diverged same-path:
  - `interface/src/hooks/usePoolData.js`
  - `futarchy-web/src/hooks/usePoolData.js`
  - `interface/src/config/markets.js`
  - `futarchy-web/src/config/markets.js`
- futarchy-web additive adapter layer:
  - `futarchy-web/src/adapters/subgraphConfigAdapter.js`
  - `futarchy-web/src/adapters/subgraphDataAdapter.js`
  - `futarchy-web/src/adapters/registryAdapter.js`
  - `futarchy-web/src/services/subgraphClient.js`
  - `futarchy-web/src/config/subgraphEndpoints.js`

Classification:

- adapter/service additions: **intentional divergence** (evolution)
- same-path hook/config drift: **unhealthy divergence** (parallel semantics)

SSoT target:

- `packages/market-data` with canonical endpoint selection, fallback, normalization, and typed output contracts

---

## 2.4 Contract config / addresses / ABI shape

File references:

- `interface/src/hooks/useContractConfig.js`
- `futarchy-web/src/hooks/useContractConfig.js`
- `interface/src/components/futarchyFi/marketPage/constants/contracts.js`
- `futarchy-web/src/components/futarchyFi/marketPage/constants/contracts.js`

Classification:

- **unhealthy divergence** (runtime-critical contract metadata and resolution logic forked)

SSoT target:

- `packages/contracts-manifest` generated from deployment artifacts
- one resolver consumed by both apps; no app-local hardcoded manifest drift

---

## 2.5 Status computation + view-model transforms

File references:

- `interface/src/components/futarchyFi/marketPage/MarketHistoryViewModel.jsx`
- `futarchy-web/src/components/futarchyFi/marketPage/MarketHistoryViewModel.jsx`
- `interface/src/components/futarchyFi/marketPage/RecentTradesDataLayer.jsx`
- `futarchy-web/src/components/futarchyFi/marketPage/RecentTradesDataLayer.jsx`
- `interface/src/components/futarchyFi/companyList/page/EventsHighlightDataTransformer.jsx`
- `futarchy-web/src/components/futarchyFi/companyList/page/EventsHighlightDataTransformer.jsx`
- `interface/src/components/futarchyFi/companyList/page/ResolvedEventsDataTransformer.jsx`
- `futarchy-web/src/components/futarchyFi/companyList/page/ResolvedEventsDataTransformer.jsx`

Classification:

- **unhealthy divergence** (status semantics and transformation logic can drift silently)

SSoT target:

- `packages/view-models` with shared status enums + transformation functions

---

## 2.6 Formatting/precision utilities

File references:

- true duplicates:
  - `interface/src/utils/formatNumber.js`
  - `futarchy-web/src/utils/formatNumber.js`
  - `interface/src/utils/formatters.js`
  - `futarchy-web/src/utils/formatters.js`
- diverged formatter:
  - `interface/src/components/futarchyFi/marketPage/page/Formatter.jsx`
  - `futarchy-web/src/components/futarchyFi/marketPage/page/Formatter.jsx`

Classification:

- core utils: **true duplicate**
- page formatter variants: **unhealthy divergence**

SSoT target:

- `packages/formatting` with one money/volume/precision policy

---

## 3) Duplicate vs divergence summary

**True duplicates (dedupe candidates):**

- wallet/chain hooks
- tx SDK helpers (`uniswapSdk`, `waitForSafeTxReceipt`)
- base format utilities

**Intentional divergence (keep but formalize contracts):**

- futarchy-web adapter/service layer (`adapters/*`, `services/subgraphClient.js`)
- provider-level composition concerns (refresh contexts)

**Unhealthy divergence (eliminate during migration):**

- tx UI orchestration wrappers
- same-path market data hook/config divergence
- contract config + manifest logic drift
- status/view-model transformations
- per-page formatter semantics

---

## 4) Migration risk quantification

Scoring model:

- Runtime criticality (1–5)
- Divergence severity (1–5)
- Cross-surface coupling (1–3)
- **Risk score = criticality × divergence × coupling**

Ranked domains:

1. **Contract config / address + ABI drift** — **75** (5×5×3) — **Critical**
2. **Pricing/data adapter split** — **75** (5×5×3) — **Critical**
3. **Tx orchestration wrapper divergence** — **60** (5×4×3) — **High**
4. **Status/view-model divergence** — **48** (4×4×3) — **High**
5. **Wallet/provider wrapper drift** — **24** (4×2×3) — **Medium**
6. **Formatting policy drift** — **18** (3×2×3) — **Medium**

Why these top risks:

- domains 1–3 directly affect tx correctness, chain safety, and user trust,
- domains 4–6 mostly affect consistency/UX correctness but can still trigger false status signals.

---

## 5) SSoT target architecture by domain

Recommended extraction targets:

- `packages/web3-runtime` → wallet/connectivity primitives
- `packages/tx-orchestrator` → approval/sign/submit/confirm/reconcile state machine
- `packages/market-data` → endpoint selection + adapter normalization
- `packages/contracts-manifest` → generated addresses/ABIs/config resolver
- `packages/view-models` → status derivation + display transforms
- `packages/formatting` → canonical numeric/price/volume formatting policy

Cutover order (risk-first):

1. contracts-manifest
2. market-data
3. tx-orchestrator
4. view-models
5. web3-runtime wrappers
6. formatting

---

## 6) Immediate quick wins (pre-extraction)

1. freeze same-path edits in high-risk diverged files unless mirrored in both repos
2. add CI guard for same-path drift allowlist (fail on non-approved divergence)
3. define shared enums for tx/reconciliation/status states now (before package extraction)
4. enforce one contract manifest source generated from deployment artifacts
5. add owner per domain for migration accountability

---

## 7) Acceptance mapping (T609)

- **Per-logic-domain comparison with file references**
  - Covered in Section 2 with explicit path references per domain.

- **Classify true duplicates vs intentional divergence**
  - Covered in Sections 2 and 3.

- **Recommend single-source-of-truth target per domain**
  - Covered in Sections 2 and 5.
