# T610 — Keep / Replace / Deprecate Matrix by Module

Date: 2026-03-01 UTC  
Parent: T595 (META-0)  
Source plan: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## 1) Purpose

Define module disposition across the current stack with explicit rationale tied to:
- **reliability impact** (operational risk if unchanged)
- **migration cost** (effort/complexity to move safely)

Required outcomes:
- coverage across frontend/contracts/data/infra
- per-module decision with risk, effort, blockers
- explicit unresolved decisions for reviewer arbitration

---

## 2) Decision rubric

Disposition labels:
- **Keep**: retain module as primary, apply targeted hardening.
- **Replace**: build successor and migrate traffic/dependencies.
- **Deprecate**: freeze changes and retire once successor is stable.

Effort scale:
- **S**: <= 1 week
- **M**: 1–3 weeks
- **L**: 1–2 months
- **XL**: > 2 months

Reliability risk scale:
- **Low / Medium / High / Critical**

---

## 3) Evidence basis

- `docs/ops/futarchy-web-redo/meta0/repo-ownership-map.md`
- `docs/ops/futarchy-web-redo/meta0/prod-dependency-inventory.md`
- `docs/ops/futarchy-web-redo/meta0/current-route-map-and-journeys.md`
- `docs/ops/futarchy-web-redo/meta0/unresolved-issues-migration-backlog.md`
- `docs/ops/recovery/failure-taxonomy.md`
- `docs/ops/recovery/detector-inventory.csv`
- `/tmp/futarchy-web-redo-epic-meta-tasks.md`

---

## 4) Disposition matrix (all major modules)

## 4.1 Frontend modules

- **FE-1 — `futarchy-fi/interface` (legacy market frontend)**
  - Disposition: **Deprecate**
  - Reliability rationale: unresolved correctness backlog and duplicate ownership path increase incident probability.
  - Migration-cost rationale: medium-cost URL parity and redirect migration; lower than continuing dual-stack maintenance.
  - Reliability risk: **High**
  - Effort: **M**
  - Dependency blockers:
    - `markets.futarchy.ai` parity for top trading journeys
    - redirect map for legacy deep links

- **FE-2 — `futarchy-fi/futarchy-web` app shell (current lineage)**
  - Disposition: **Keep (as migration base), then split by subdomain responsibilities**
  - Reliability rationale: currently carries active flows; abrupt replacement would increase near-term outage risk.
  - Migration-cost rationale: reusing shell reduces bootstrapping cost while enabling staged decomposition.
  - Reliability risk: **Medium-High**
  - Effort: **L**
  - Dependency blockers:
    - shared wallet/transaction package
    - unified data-access contracts

- **FE-3 — Markets terminal UI module (target `markets.futarchy.ai`)**
  - Disposition: **Replace (targeted rewrite)**
  - Reliability rationale: known slippage/approval/finalized-state correctness issues on current path; core trading blast radius.
  - Migration-cost rationale: higher upfront cost but lower long-run ops burden than patching fragmented legacy behavior.
  - Reliability risk: **Critical**
  - Effort: **L/XL**
  - Dependency blockers:
    - deterministic quote + simulation engine
    - candles/registry data consistency
    - wallet tx state machine hardening

- **FE-4 — Townhall governance surface (target `townhall.futarchy.ai`)**
  - Disposition: **Replace**
  - Reliability rationale: current endpoint behavior is auth redirect shell, not production governance lifecycle UX.
  - Migration-cost rationale: required to reach product intent; incremental patching of redirect shell is non-viable.
  - Reliability risk: **Medium**
  - Effort: **L**
  - Dependency blockers:
    - proposal lifecycle APIs
    - role/auth session model
    - cross-link contracts to markets/fao

- **FE-5 — `futarchy-fi/fao_interface` (target `fao.futarchy.ai`)**
  - Disposition: **Keep (promote) with hardening**
  - Reliability rationale: already aligned to target FAO surface; replace would add avoidable execution risk.
  - Migration-cost rationale: moderate hardening cost is lower than fresh rebuild.
  - Reliability risk: **Medium**
  - Effort: **M/L**
  - Dependency blockers:
    - DNS and TLS provisioning
    - contract read/write validation
    - treasury metrics and dependency health instrumentation

- **FE-6 — Landing/router experience (`futarchy.ai`)**
  - Disposition: **Replace (canonical hub implementation)**
  - Reliability rationale: current navigation ambiguity and dead-end paths harm routing reliability and user completion.
  - Migration-cost rationale: moderate; concentrated content/routing work with high UX payoff.
  - Reliability risk: **Medium**
  - Effort: **M**
  - Dependency blockers:
    - destination readiness criteria from townhall/fao/markets
    - stable cross-domain link contract

## 4.2 Contract modules

- **SC-1 — `futarchy-fi/FAO` smart contracts**
  - Disposition: **Keep**
  - Reliability rationale: replacing contracts during web migration introduces highest irreversibility risk.
  - Migration-cost rationale: rewrite cost high and unnecessary for current scope; prefer compatibility + verification.
  - Reliability risk: **High** (change risk, not baseline runtime risk)
  - Effort: **M** (hardening and verification, not rewrite)
  - Dependency blockers:
    - formal owner/approver release policy
    - canonical address registry + environment mapping

- **SC-2 — Deployment/control scripts (`futarchy-orchestrator`)**
  - Disposition: **Replace (incremental control-plane refactor)**
  - Reliability rationale: current deploy coupling and governance ambiguity increase bad-release risk.
  - Migration-cost rationale: medium-high but justified by reduced deployment failure probability.
  - Reliability risk: **High**
  - Effort: **M/L**
  - Dependency blockers:
    - approval workflow standardization
    - rollback automation hooks
    - env/config consistency contract

## 4.3 Data modules

- **DA-1 — Indexers/subgraphs (`futarchy-subgraphs`)**
  - Disposition: **Keep with major hardening**
  - Reliability rationale: foundational for registry/proposal/market state; direct replacement risk is high.
  - Migration-cost rationale: hardening is cheaper and safer than full replacement in MVP window.
  - Reliability risk: **High**
  - Effort: **M/L**
  - Dependency blockers:
    - explicit ownership + on-call
    - freshness/error SLO instrumentation
    - replay/backfill runbooks

- **DA-2 — Charts/market data API (`futarchy-charts`)**
  - Disposition: **Replace internals; keep external contract stable**
  - Reliability rationale: candles confidence and fallback behavior currently weakest link for market UX.
  - Migration-cost rationale: internal refactor behind stable API lowers migration breakage while fixing reliability.
  - Reliability risk: **Critical**
  - Effort: **L**
  - Dependency blockers:
    - indexer lag reduction
    - schema/query contract tests
    - synthetic fixture validation

- **DA-3 — Supabase-backed reads/writes**
  - Disposition: **Keep short-term; decide selective replacement post-MVP**
  - Reliability rationale: active dependency with unclear ownership; immediate removal is high disruption risk.
  - Migration-cost rationale: staged replacement avoids broad data migration risk in MVP phase.
  - Reliability risk: **Medium**
  - Effort: **M**
  - Dependency blockers:
    - schema ownership inventory
    - consumer map of critical queries
    - fallback read model decision

## 4.4 Infra/platform modules

- **IF-1 — Domain topology and routing (`futarchy.ai`, `townhall`, `fao`, `markets`)**
  - Disposition: **Replace (explicit subdomain routing model)**
  - Reliability rationale: current unresolved DNS and auth-redirect-only behavior blocks dependable user entry paths.
  - Migration-cost rationale: moderate with high launch-critical benefit.
  - Reliability risk: **High**
  - Effort: **M**
  - Dependency blockers:
    - DNS/TLS automation
    - cutover sequence and health checks
    - redirect/deprecation policy

- **IF-2 — Frontend hosting/deploy model**
  - Disposition: **Keep runtime class, replace deployment model to app-isolated pipelines**
  - Reliability rationale: shared/blended deploy paths increase blast radius and rollback ambiguity.
  - Migration-cost rationale: medium-high; strong payoff in release safety and ownership clarity.
  - Reliability risk: **Medium-High**
  - Effort: **M/L**
  - Dependency blockers:
    - per-app CI/CD templates
    - environment segregation
    - release/rollback playbooks

- **IF-3 — Wallet connectivity stack (Wagmi/RainbowKit/WalletConnect/Safe integrations)**
  - Disposition: **Keep core libraries, replace integration architecture (shared package)**
  - Reliability rationale: library layer is mature; integration inconsistency causes user-visible chain/approval errors.
  - Migration-cost rationale: medium and tractable; much lower than replacing ecosystem libraries.
  - Reliability risk: **High**
  - Effort: **M**
  - Dependency blockers:
    - shared tx orchestration package
    - unified chain-state handling
    - regression suite for supported wallets/networks

- **IF-4 — Recovery/watchdog/task-health loop**
  - Disposition: **Keep and expand**
  - Reliability rationale: existing automation reduces MTTR baseline but coverage/ownership gaps remain.
  - Migration-cost rationale: low-medium incremental investment with immediate resilience gains.
  - Reliability risk: **Medium**
  - Effort: **S/M**
  - Dependency blockers:
    - detector owner + backup mapping
    - incident lifecycle correlation IDs
    - stale detector cleanup policy

---

## 5) Unresolved decisions for reviewer arbitration

- **AR-1: Legacy interface sunset strategy**
  - Decision required: immediate freeze + redirects vs phased coexistence.
  - Why unresolved: legacy deep-link parity is not fully validated.

- **AR-2: Supabase long-term role**
  - Decision required: durable system-of-record scope vs migration to unified indexed read/write model.
  - Why unresolved: consumer inventory and ownership map incomplete.

- **AR-3: Charts modernization mode**
  - Decision required: in-place refactor vs side-by-side rebuild behind compatibility adapter.
  - Why unresolved: reliability urgency is high; cost/risk tradeoff depends on team bandwidth.

- **AR-4: Townhall authentication model**
  - Decision required: centralized auth redirect pattern vs native app wallet/session model.
  - Why unresolved: current surface does not represent target governance lifecycle UX.

- **AR-5: Orchestrator governance model**
  - Decision required: retain current repo with policy overlays vs adopt stricter centralized release control plane.
  - Why unresolved: approval ownership and rollback authority are not yet formalized.

- **AR-6: Hosting standardization policy**
  - Decision required: single hosting standard vs mixed strategy by subdomain criticality.
  - Why unresolved: present topology indicates mixed paths with unclear SLO ownership.

---

## 6) Recommended sequencing (risk-first)

1. Resolve arbitration items AR-1..AR-6.
2. Execute highest user-risk replacements first (`FE-3`, `FE-4`, `IF-1`).
3. In parallel harden foundational keep modules (`SC-1`, `DA-1`, `IF-4`).
4. Run legacy deprecations (`FE-1`) only after replacement parity + redirect test pass.

---

## 7) Acceptance mapping (T610)

- **Matrix spans frontend/contracts/data/infra modules:** sections 4.1–4.4.
- **Each decision includes risk, effort, dependency blockers:** every module entry includes all three explicitly.
- **Unresolved decisions listed for reviewer arbitration:** section 5.
