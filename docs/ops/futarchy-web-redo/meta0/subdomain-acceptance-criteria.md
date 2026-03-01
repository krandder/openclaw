# T611 — Subdomain Acceptance Criteria (MVP Gates vs Post-MVP)

Date: 2026-03-01 UTC  
Parent: T595 (META-0)  
Source plan: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## 1) Purpose and decision rule

This document defines release acceptance criteria for:
- `futarchy.ai`
- `townhall.futarchy.ai`
- `fao.futarchy.ai`
- `markets.futarchy.ai`

**Gate rule (MVP):**
- MVP launch is blocked unless **all `*-MVP-*` criteria pass** and **all global `G-MVP-*` criteria pass**.

**Gate rule (Post-MVP):**
- `*-PMVP-*` criteria are planned hardening targets after stable launch.
- They do not block first cutover, but they must be tracked as release objectives for the first post-launch cycle.

---

## 2) Criterion format (testable + unambiguous)

Every criterion includes:
- **ID**
- **Type:** `Functional` | `Non-functional` | `Observability` | `Rollback`
- **Gate:** `MVP` or `Post-MVP`
- **Verification method:** exact test/probe/report
- **Pass condition:** numeric or binary, with no placeholders

---

## 3) Global gates (apply to all 4 subdomains)

### 3.1 MVP global gates

- **G-MVP-01**
  - Type: Non-functional
  - Verification: `dig` + `curl -I` for each hostname (`futarchy.ai`, `townhall.futarchy.ai`, `fao.futarchy.ai`, `markets.futarchy.ai`).
  - Pass: all 4 hostnames resolve publicly; HTTPS handshake succeeds; cert chain valid and not expired.

- **G-MVP-02**
  - Type: Observability
  - Verification: monitoring config + live probe check.
  - Pass: each subdomain has:
    - at least one uptime probe (60s interval), and
    - at least one error-rate signal wired to alerting.

- **G-MVP-03**
  - Type: Rollback
  - Verification: runbook review + rollback dry-run evidence for each subdomain.
  - Pass: each subdomain has a documented rollback procedure to last-known-good version and demonstrated rollback time <= 20 minutes.

- **G-MVP-04**
  - Type: Non-functional
  - Verification: cross-surface smoke suite (anonymous + connected wallet paths where applicable).
  - Pass: smoke pass rate >= 95% and zero critical-severity failures.

- **G-MVP-05**
  - Type: Non-functional
  - Verification: 7-day pre-launch stability window.
  - Pass: no unresolved Sev-1 incidents and no unresolved data-integrity incident affecting user-visible balances/prices/proposal status.

### 3.2 Post-MVP global gates

- **G-PMVP-01**
  - Type: Non-functional
  - Verification: 30-day SLO report.
  - Pass:
    - `futarchy.ai` availability >= 99.9%
    - `townhall`, `fao`, `markets` availability >= 99.5%

- **G-PMVP-02**
  - Type: Observability
  - Verification: journey correlation audit.
  - Pass: top 5 user journeys per subdomain have complete correlation IDs from frontend events to backend traces.

- **G-PMVP-03**
  - Type: Rollback
  - Verification: game-day records.
  - Pass: at least one successful rollback simulation per subdomain in the last 60 days.

---

## 4) `futarchy.ai` acceptance criteria (Landing / Router)

### MVP

- **LAND-MVP-01**
  - Type: Functional
  - Verification: link crawler + browser smoke.
  - Pass: primary navigation links to `townhall`, `fao`, `markets` return 2xx/3xx as expected and load destination root page without dead links.

- **LAND-MVP-02**
  - Type: Functional
  - Verification: content checklist.
  - Pass: landing renders all 3 destination cards with purpose text, status badge, and destination CTA.

- **LAND-MVP-03**
  - Type: Non-functional
  - Verification: Lighthouse (mobile + desktop, production build).
  - Pass: LCP p75 <= 2.5s and CLS <= 0.1 on baseline profile.

- **LAND-MVP-04**
  - Type: Observability
  - Verification: analytics payload inspection.
  - Pass: events `landing_view`, `card_click_townhall`, `card_click_fao`, `card_click_markets` emitted with `timestamp`, `sessionId`, `destinationHost`.

- **LAND-MVP-05**
  - Type: Rollback
  - Verification: deploy rollback dry-run.
  - Pass: prior stable landing build restored in <= 15 minutes; no broken outbound links after rollback.

### Post-MVP

- **LAND-PMVP-01**
  - Type: Functional
  - Verification: localization test set.
  - Pass: at least 2 languages fully localized for all visible copy and CTA links.

- **LAND-PMVP-02**
  - Type: Observability
  - Verification: funnel report.
  - Pass: source-to-destination conversion tracked by campaign/referrer for all three destination cards.

---

## 5) `townhall.futarchy.ai` acceptance criteria (Governance lifecycle)

### MVP

- **TH-MVP-01**
  - Type: Functional
  - Verification: end-to-end read journey test.
  - Pass: proposal list -> proposal detail -> linked market navigation works in anonymous and connected-wallet states.

- **TH-MVP-02**
  - Type: Functional
  - Verification: state-matrix test against fixture dataset.
  - Pass: each proposal state (`queued`, `evaluating`, `settled`, or canonical equivalent) displays consistently in list and detail views.

- **TH-MVP-03**
  - Type: Functional
  - Verification: cross-link parameter validation.
  - Pass: every market-linked proposal opens `markets.futarchy.ai` with valid, resolvable route params.

- **TH-MVP-04**
  - Type: Non-functional
  - Verification: API latency test under agreed MVP load profile.
  - Pass: proposal list/detail API p95 <= 800ms; non-2xx rate < 1.0%.

- **TH-MVP-05**
  - Type: Observability
  - Verification: event and trace audit.
  - Pass: events exist for proposal list view, proposal detail view, lifecycle transition render, outbound market click; all include `proposalId` and `correlationId`.

- **TH-MVP-06**
  - Type: Rollback
  - Verification: release rollback drill with data-compatibility check.
  - Pass: previous version restored in <= 20 minutes and historical proposal data remains readable.

### Post-MVP

- **TH-PMVP-01**
  - Type: Functional
  - Verification: role-based create-flow test.
  - Pass: draft -> publish flow enforces role gates and validation, with deterministic error copy on rejection.

- **TH-PMVP-02**
  - Type: Observability
  - Verification: lifecycle failure alert test.
  - Pass: failed transition emits actionable alert including `proposalId`, failed stage, and retry guidance.

---

## 6) `fao.futarchy.ai` acceptance criteria (FAO portal)

### MVP

- **FAO-MVP-01**
  - Type: Functional
  - Verification: wallet + tx smoke.
  - Pass: supported wallet connects and at least one configured core transaction path (buy/sell/ragequit) completes end-to-end with confirmed or actionable-failed outcome.

- **FAO-MVP-02**
  - Type: Functional
  - Verification: treasury panel snapshot test.
  - Pass: treasury metrics render with numeric values and visible source timestamp; no `null`, `NaN`, or placeholder leakage in normal mode.

- **FAO-MVP-03**
  - Type: Functional
  - Verification: quote/receipt reconciliation test.
  - Pass: post-submit executed amount is within configured slippage bound from pre-submit quote.

- **FAO-MVP-04**
  - Type: Non-functional
  - Verification: failure-path UX test.
  - Pass: wrong network, user-rejected signature, and on-chain revert each show clear error reason + next action.

- **FAO-MVP-05**
  - Type: Observability
  - Verification: tx-funnel telemetry audit.
  - Pass: events `connect_wallet`, `quote_rendered`, `tx_submitted`, `tx_confirmed|tx_failed` captured with `chainId`, `walletType`, and `txHash` (when available).

- **FAO-MVP-06**
  - Type: Rollback
  - Verification: feature-flag kill-switch drill.
  - Pass: write actions disabled in <= 5 minutes while read-only portfolio/treasury views remain available.

### Post-MVP

- **FAO-PMVP-01**
  - Type: Functional
  - Verification: accessibility audit.
  - Pass: WCAG 2.2 AA pass for keyboard navigation, focus visibility, and contrast on all transaction-critical screens.

- **FAO-PMVP-02**
  - Type: Non-functional
  - Verification: 24-hour soak test.
  - Pass: no memory-leak regression and no error-rate drift above +20% from baseline during sustained load.

---

## 7) `markets.futarchy.ai` acceptance criteria (Lean trading terminal)

### MVP

- **MK-MVP-01**
  - Type: Functional
  - Verification: core trade journey test.
  - Pass: market list -> market detail -> quote -> submit -> post-trade state succeeds on supported wallet/network.

- **MK-MVP-02**
  - Type: Functional
  - Verification: slippage/min-received contract + UI test.
  - Pass: confirmation view always shows expected output and minimum received; on-chain execution enforces configured minimum bound.

- **MK-MVP-03**
  - Type: Functional
  - Verification: finalized-market state regression test.
  - Pass: invalid "event probability" display is absent for finalized/closed markets.

- **MK-MVP-04**
  - Type: Functional
  - Verification: allowance state-machine test.
  - Pass: approval prompt does not appear when allowance is already sufficient.

- **MK-MVP-05**
  - Type: Non-functional
  - Verification: render and chart performance test.
  - Pass: market detail initial critical render <= 2.0s p75; chart refresh jitter remains within visual tolerance budget.

- **MK-MVP-06**
  - Type: Non-functional
  - Verification: mobile regression suite on defined viewport matrix.
  - Pass: no critical layout or interaction breakages on trade panel and confirmation path.

- **MK-MVP-07**
  - Type: Observability
  - Verification: trade telemetry + dependency probe audit.
  - Pass: full funnel telemetry present and health probes active for candles, registry, and RPC dependencies.

- **MK-MVP-08**
  - Type: Rollback
  - Verification: trading kill-switch drill.
  - Pass: trading actions disabled in <= 5 minutes while read-only market data pages continue serving.

### Post-MVP

- **MK-PMVP-01**
  - Type: Functional
  - Verification: assistive helper deterministic test.
  - Pass: advanced helper output is deterministic for same inputs and never blocks manual order flow.

- **MK-PMVP-02**
  - Type: Observability
  - Verification: data-quality alert simulation.
  - Pass: candle/spot mismatch alert triggers within 2 minutes and includes market identifier + discrepancy magnitude.

---

## 8) Explicit MVP vs Post-MVP scope

**MVP launch checklist (must pass):**
- all `G-MVP-*`
- all `LAND-MVP-*`
- all `TH-MVP-*`
- all `FAO-MVP-*`
- all `MK-MVP-*`

**Post-MVP hardening checklist (planned commitments):**
- all `G-PMVP-*`
- all `LAND-PMVP-*`
- all `TH-PMVP-*`
- all `FAO-PMVP-*`
- all `MK-PMVP-*`

---

## 9) Verification evidence required for sign-off

For each criterion, reviewer sign-off requires attached evidence:
- test run ID or dashboard screenshot
- environment + timestamp
- pass/fail result
- owner

If evidence is missing, criterion is treated as **not passed**.

---

## 10) Acceptance mapping (T611)

- **Functional + non-functional + observability + rollback criteria:** covered globally and per-subdomain (sections 3–7).
- **Each criterion testable and unambiguous:** each item has explicit verification method + numeric/binary pass condition.
- **Explicit MVP gate vs post-MVP items:** sections 1 and 8 define deterministic launch gating.
