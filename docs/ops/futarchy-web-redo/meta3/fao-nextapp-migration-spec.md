# WEBREDO-M3-01 — FAO Static Stub -> Production Next.js App Migration Spec

Date: 2026-03-03  
Task: T657  
Parent: T598 (META-3)  
Status: Execution-ready  
Target host: `fao.futarchy.ai`

## Objective

Define a production migration from the current FAO static stub to a full Next.js application with typed routing, deterministic data/transaction behavior, and compatibility with META-1 shared platform foundations.

---

## 1) Current-state assumptions

- Current FAO surface is static/stubbed and not suitable for production transaction flows.
- Domain ownership remains `fao.futarchy.ai`.
- Existing Futarchy ecosystem patterns (wallet handling, tx lifecycle, health/freshness signaling) must remain consistent with Townhall and other app surfaces.

---

## 2) Target architecture (Next.js production app)

## 2.1 Framework baseline

- Next.js App Router (`app/`), TypeScript-first.
- Server Components by default for read-heavy views.
- Client Components only where wallet interaction/real-time interactivity is required.
- Route handlers for server-side proxy/aggregation where needed.

## 2.2 High-level module boundaries

- **Presentation layer**: pages, route segments, shared UI composition.
- **Feature layer**: sale, holdings, ragequit/exit, treasury, activity, risk disclosures.
- **Platform adapter layer**: wallet connector, contract client, tx orchestrator, telemetry, runtime config.
- **Data access layer**: indexer/subgraph reads, RPC reads, quote service adapters.

## 2.3 Rendering strategy

- SSR/streaming for initial data-heavy pages.
- ISR/static for low-volatility informational routes.
- Client hydration only for interactive subtrees (forms, wallet actions, live panels).

---

## 3) Explicit app structure and route map

## 3.1 Repository layout (app-specific)

```text
apps/fao-web/
  app/
    (marketing)/
      page.tsx                        # Landing / overview
      learn/page.tsx                  # Product/risk docs entry
    (app)/
      dashboard/page.tsx              # Unified account + sale overview
      sale/page.tsx                   # Buy/sell primary flow
      holdings/page.tsx               # Portfolio + exposure
      ragequit/page.tsx               # Exit flow and previews
      treasury/page.tsx               # Treasury metrics and provenance
      activity/page.tsx               # Historical activity feed
      status/page.tsx                 # Dependency/system health
      disclosures/page.tsx            # Parameter/risk disclosures
    proposal/[proposalId]/page.tsx    # If proposal-linked FAO detail needed
    api/
      quote/route.ts                  # Server quote aggregation/gating
      health/route.ts                 # Health summary endpoint
      telemetry/route.ts              # Optional server-side event intake
    layout.tsx
    global-error.tsx
    not-found.tsx
  src/
    features/
      sale/
      holdings/
      ragequit/
      treasury/
      activity/
      status/
      disclosures/
    components/
      primitives/
      shared/
    lib/
      runtime-config/
      format/
      guards/
    state/
    telemetry/
    tests/
```

## 3.2 Route map to user journeys

- `/` -> FAO overview, primary CTA to sale/dashboard.
- `/dashboard` -> account summary and cross-feature status.
- `/sale` -> buy/sell flow with quote + safeguards.
- `/holdings` -> positions/PnL/distribution + freshness signals.
- `/ragequit` -> controlled exit flow with impact previews and confirmations.
- `/treasury` -> treasury transparency metrics with source timestamps.
- `/activity` -> indexed activity and transaction history.
- `/status` -> data source/system dependency health.
- `/disclosures` -> risk banners, parameter changes, policy disclosures.

Optional deep-link routes:
- `/proposal/[proposalId]` -> context-linked FAO view for governance coupling.

## 3.3 Error and fallback routes

- `global-error.tsx` -> uncaught runtime error boundary with incident id/correlation id display.
- `not-found.tsx` -> invalid route handling.
- per-route loading/error boundaries for data-heavy routes (`sale`, `holdings`, `treasury`, `activity`).

---

## 4) Migration and cutover sequence (with rollback)

## 4.1 Phase 0 — Preparation

- establish Next app skeleton and routing shell behind non-production host/path.
- wire shared platform dependencies in compatibility mode (see Section 5).
- define parity checklist against static stub pages/content.

Exit criteria:
- route map implemented and reachable.
- baseline CI (lint/typecheck/unit/smoke) passing.

## 4.2 Phase 1 — Read-path migration

- migrate read-only routes first (`/`, `/status`, `/disclosures`, partial `/treasury`).
- integrate real data freshness/provenance indicators.
- keep write paths disabled or feature-flagged.

Exit criteria:
- read surfaces render with deterministic fallback states.
- no unhandled loading/error states.

## 4.3 Phase 2 — Interactive flow migration

- enable `/sale`, `/holdings`, `/ragequit` interactive flows.
- integrate wallet + tx lifecycle + reconciliation states.
- gate risky actions with simulation/validation.

Exit criteria:
- end-to-end write-path test cases pass in staging.
- safe-wallet and EOA variants verified.

## 4.4 Phase 3 — Parallel run / shadow validation

- run static stub and Next app in parallel (shadow path or canary host).
- compare critical metrics: quote consistency, tx outcome states, latency, error classes.
- validate telemetry parity and no regression in incident rate.

Exit criteria:
- parity thresholds met for agreed observation window.
- launch gate approved by reviewer/operator.

## 4.5 Phase 4 — Production cutover

- switch `fao.futarchy.ai` routing to Next app target.
- keep static stub artifact available as warm rollback target.
- increase traffic progressively if weighted/canary routing is available; otherwise perform atomic cutover with high-frequency monitoring.

Cutover runbook sequence (required):
1. freeze non-essential deploys,
2. verify staging candidate commit/tag and config checksum,
3. apply routing change (DNS/edge/app gateway depending on infra),
4. run immediate synthetic checks (`/`, `/sale`, `/holdings`, `/status`, wallet smoke),
5. monitor 15-minute heightened window before declaring stable.

Post-cutover checks (required):
- route availability and health endpoint green.
- wallet connect + quote + submit smoke checks.
- telemetry ingestion and error rates within threshold.

## 4.6 Rollback plan

Rollback triggers:
- critical flow breakage (wallet/sign/submit/reconcile)
- sustained elevated error rate above threshold
- data integrity mismatch in balances/quotes
- privacy/security regression

Rollback actions:
1. revert domain routing to static stub target
2. disable write-path feature flags in Next app
3. preserve incident and telemetry artifacts
4. open blocker incident/task with failed criteria

Rollback SLO:
- decision-to-rollback completion <= 15 minutes.

---

## 5) Compatibility with META-1 shared platform foundations (required)

FAO Next app must consume shared packages/interfaces (or agreed adapters) from META-1 direction:

- `design-tokens/ui` for typography, spacing, semantic colors, and component primitives.
- `contract-client` for chain interactions and typed read/write methods.
- `wallet-connector` for EOA/Safe/connectivity states.
- `tx-orchestrator` for transaction state machine + confirmation/reconciliation handling.
- `runtime-config` + `feature-flags` for environment and controlled rollout.
- `telemetry` for canonical event taxonomy + error reporting.
- `test-harness` for deterministic E2E/unit fixture execution.

Compatibility requirements:
- no app-local fork of tx state semantics.
- no app-local fork of wallet error taxonomy.
- number/currency formatting uses shared formatting contracts.
- severity/health labels align with canonical model (`healthy|warning|degraded|critical|unknown` where applicable).
- if shared platform package contract check fails at build/runtime bootstrap, affected feature must fail closed (guarded unavailable state) rather than silently substituting local semantics.

---

## 6) Cross-cutting non-functional requirements

- **Reliability**: deterministic loading/error states; no silent failure in tx flows.
- **Performance**: mobile-first route budgets and progressive hydration.
- **Security/privacy**: no leakage of sensitive wallet/session data in logs or client telemetry.
- **Accessibility**: keyboard + screen-reader support and color-independent risk signaling.
- **Observability**: correlation ids across quote, tx, reconciliation, and API boundaries.

---

## 7) Verification and launch-gate checklist

Must be green before cutover:

- route-map completeness vs this spec
- shared foundation compatibility checks passed
- critical user journey E2E tests passing:
  - connect wallet -> quote -> submit -> confirm -> reconcile
  - holdings refresh and provenance display
  - ragequit preview and guarded confirmation
- rollback drill executed successfully in staging
- operational runbook published with owner/on-call mapping

---

## 8) Risks and mitigations

- **Risk: route or state divergence from other Futarchy surfaces**  
  Mitigation: enforce shared package usage and contract tests.

- **Risk: cutover introduces hidden tx reconciliation regressions**  
  Mitigation: shadow run with parity comparison and explicit post-cutover smoke suite.

- **Risk: wallet-specific breakage (Safe/WalletConnect)**  
  Mitigation: pre-cutover matrix including EOA + Safe + WalletConnect variants.

- **Risk: rollback friction under pressure**  
  Mitigation: keep static artifact warm and automate routing reversion steps.

---

## 9) Acceptance mapping

This spec satisfies T657 acceptance by defining:

- **Explicit app structure and route map**: concrete Next.js app layout and user-facing route matrix.
- **Migration/cutover sequence with rollback**: phased migration plan, cutover checks, trigger-based rollback with SLO.
- **Compatibility with shared platform foundations (META-1)**: mandatory package/interface alignment and canonical semantics constraints.
