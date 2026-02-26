# T614 — Futarchy Web Redo Scope Freeze (v1 vs v1.1)

Date: 2026-02-26 UTC  
Parent: T595 (META-0)  
Source plan: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## Purpose

Freeze delivery boundaries so execution teams can ship without re-opening scope every sprint.

- **v1** = launchable baseline with reliability and migration-critical functionality
- **v1.1** = first stabilization/expansion wave after v1 launch hardening

## Evidence inputs used

- Program split and carry-over backlog: `/tmp/futarchy-web-redo-epic-meta-tasks.md`
- Module dispositions: `docs/ops/futarchy-web-redo/meta0/module-disposition-matrix.md`
- Route/UX breakpoints: `docs/ops/futarchy-web-redo/meta0/current-route-map-and-journeys.md`
- Carry-over issue clusters: `docs/ops/futarchy-web-redo/meta0/unresolved-issues-migration-backlog.md`
- Acceptance gates by subdomain: `docs/ops/futarchy-web-redo/meta0/subdomain-acceptance-criteria.md`
- NFR baseline/SLO targets: `docs/ops/futarchy-web-redo/meta0/non-functional-requirements.md`
- Dependency risk profile: `docs/ops/futarchy-web-redo/meta0/prod-dependency-inventory.md`

---

## 1) Scope buckets

## MUST-HAVE (v1 freeze)

### A) Surface readiness
1. `futarchy.ai` live routing hub with working links to `townhall`, `fao`, `markets`
2. `townhall.futarchy.ai` proposal list/detail + market link flows
3. `fao.futarchy.ai` core wallet + quote + submit transaction path
4. `markets.futarchy.ai` lean market list/detail/trade terminal

### B) Critical carry-over correctness (from section 4 backlog)
1. `futarchy-web#20` unresolved items **B, 14, 23, 26** (execution correctness)
2. `futarchy-web#64` remove invalid probability display behavior
3. `futarchy-web#45` mobile critical layout fixes
4. Interface bug cluster equivalents for:
   - chain switching correctness
   - slippage/min received consistency
   - finalized-state correctness
   - post-trade UX state integrity

### C) Data/reliability minimum
1. Registry + candles production probes active
2. Index freshness SLI reporting enabled
3. SLO dashboards for all 4 subdomains with alert routing
4. Rollback playbook per subdomain (tested at least once)

### D) Legal/risk minimum
1. Required disclaimer contexts for all high-risk flows (trade/treasury/proposal-linked market actions)
2. Jurisdiction/eligibility touchpoints live at required gates
3. Versioned legal-copy slot framework (copy text can be counsel-updated without code re-architecture)

---

## SHOULD-HAVE (v1.1 target)

1. `futarchy-web#63` trade assist helper (non-blocking guidance)
2. `futarchy-web#62` deeper non-custodial market page rework beyond MVP baseline
3. Expanded Townhall authoring flows (proposal draft/publish with role-aware guardrails)
4. FAO accessibility hardening (AA + keyboard/screen reader edge cases)
5. Advanced market chart quality improvements (axis jitter and depth overlays refinements)
6. Dependency-tagged SLO decomposition (not only aggregate watchdog health)
7. Additional localization and content-ops enhancements on landing

---

## DEFERRED (post-v1.1 unless risk escalates)

1. Broad multi-language rollout beyond initial hooks
2. Full advanced strategy toolchain in Markets terminal
3. Deep analytics attribution expansion beyond core funnel telemetry
4. Large-scale architecture rewrites with no direct reliability or migration impact
5. Non-critical backlog noise from cluster C8 (unless promoted by reviewer)

---

## 2) Dependency-aware sequencing notes

## Sequence S0 → S4

### S0 (pre-build gate)
- Freeze module decisions requiring arbitration (AD-1..AD-6 from T610)
- Confirm owner + backup owner for critical data and deploy modules

### S1 (foundation and reliability)
- Shared wallet/data/tx foundations and endpoint contracts
- Data-plane probes + freshness telemetry
- DNS/TLS and deployment pipeline isolation per subdomain

### S2 (markets first)
- Deliver markets core execution flow with carry-over correctness fixes
- Validate slippage/min-received and finalized-state handling

### S3 (townhall + fao)
- Townhall proposal lifecycle views and cross-links
- FAO transaction + treasury visibility baseline

### S4 (landing + cutover)
- Landing routing and migration messaging
- Production cutover/release gates and rollback drill completion

Critical blockers that can halt v1:
1. Candles/registry health remains red without stable fallback
2. Unresolved wallet/network execution correctness
3. Missing legal/eligibility gating in high-risk flows
4. No proven rollback path

---

## 3) v1 exit criteria (scope freeze enforcement)

v1 can exit only if all are true:
1. All MUST-HAVE items above complete
2. All global MVP gates in `subdomain-acceptance-criteria.md` pass
3. NFR MVP thresholds met (or approved temporary exception with expiry)
4. No open Critical-severity migration blocker from carry-over set

Change control rule:
- Any new item proposed for v1 after freeze requires reviewer approval + explicit displacement of an existing in-scope item.

---

## 4) Signed-off assumptions (for reviewer confirmation)

These assumptions are treated as accepted unless reviewer marks otherwise:

1. **Assumption A1:** Contracts are kept (no full contract rewrite in v1/v1.1 window).
2. **Assumption A2:** `interface` is not expanded; migration path prioritizes `markets` surface.
3. **Assumption A3:** Data-plane hardening is mandatory before declaring markets stable.
4. **Assumption A4:** Legal copy framework ships in v1 even if final text is counsel-iterated.
5. **Assumption A5:** v1.1 is the first wave for non-critical UX expansion and helper features.
6. **Assumption A6:** Post-v1.1 structural rewrites require separate RFC and are out of this freeze.

Reviewer action:
- Mark each A1..A6 as `accept` / `revise` during review.

---

## 5) Explicit out-of-scope list (v1 + v1.1)

1. Full redesign of contract layer or token economics
2. New chain/network expansion beyond currently supported production paths
3. Enterprise/compliance feature sets beyond baseline jurisdiction/eligibility warnings
4. Non-essential marketing microsites and campaign tooling
5. Experimental AI/assistant features not tied to critical user journeys
6. Non-critical “nice-to-have” issue backlog not mapped to migration-critical clusters

---

## 6) Scope freeze summary

- **v1:** ship reliable, legally-gated, migration-safe core surfaces with critical backlog fixes.
- **v1.1:** improve depth/usability and reduce operational risk further without reopening architecture wholesale.
- **Out-of-scope:** any work that does not materially improve migration safety, reliability, or core user completion.
