# T611 — Subdomain Acceptance Criteria (MVP vs Post-MVP)

Date: 2026-02-26 UTC  
Parent: T595 (META-0)  
Source plan: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## Scope

Target surfaces:
- `futarchy.ai` (landing/router)
- `townhall.futarchy.ai` (governance lifecycle app)
- `fao.futarchy.ai` (FAO portal)
- `markets.futarchy.ai` (lean trading terminal)

## Criteria format

Each criterion is testable with:
- **ID**
- **Type** (`Functional` / `Non-functional` / `Observability` / `Rollback`)
- **Gate** (`MVP` or `Post-MVP`)
- **Verification method**
- **Pass condition** (unambiguous)

---

## Global release gates (apply to all 4 subdomains)

### MVP global gates

- **G-MVP-01**
  - Type: Non-functional
  - Verification: DNS + HTTPS check (`dig`, `curl -I`) for all 4 hostnames.
  - Pass: All subdomains resolve publicly and return valid TLS certificate chain.

- **G-MVP-02**
  - Type: Observability
  - Verification: Health endpoint/synthetic monitor checks present in dashboard or watcher config.
  - Pass: Each subdomain has at least one uptime probe and one error-rate signal wired to alerting.

- **G-MVP-03**
  - Type: Rollback
  - Verification: Runbook presence check.
  - Pass: Single-command or single-procedure rollback documented for each subdomain with last-known-good target.

- **G-MVP-04**
  - Type: Non-functional
  - Verification: Cross-surface smoke suite (anonymous + connected wallet path where relevant).
  - Pass: ≥95% smoke pass rate with zero critical-severity failures.

### Post-MVP global gates

- **G-PMVP-01**
  - Type: Non-functional
  - Verification: 30-day SLO report.
  - Pass: Availability SLO met for each subdomain (target agreed in SRE policy; no unresolved Sev-1 incidents).

- **G-PMVP-02**
  - Type: Observability
  - Verification: Trace/event completeness audit.
  - Pass: User-journey funnel events and backend traces correlate for top 5 journeys on each app.

- **G-PMVP-03**
  - Type: Rollback
  - Verification: Game-day drill records.
  - Pass: At least one successful rollback simulation per subdomain completed in last 60 days.

---

## `futarchy.ai` (Landing / Traffic Router)

### MVP criteria

- **LAND-MVP-01**
  - Type: Functional
  - Verification: Link audit + browser smoke.
  - Pass: Primary nav links to `townhall`, `fao`, `markets` have 0 dead links and open target subdomain successfully.

- **LAND-MVP-02**
  - Type: Functional
  - Verification: Content acceptance checklist.
  - Pass: Landing includes clear product cards for all three destination surfaces with purpose + status.

- **LAND-MVP-03**
  - Type: Non-functional
  - Verification: Lighthouse or equivalent perf run (desktop + mobile).
  - Pass: Largest contentful paint <= 2.5s p75 on baseline test profile.

- **LAND-MVP-04**
  - Type: Observability
  - Verification: Analytics event inspection.
  - Pass: `landing_view`, `card_click_townhall`, `card_click_fao`, `card_click_markets` events emitted with valid metadata.

- **LAND-MVP-05**
  - Type: Rollback
  - Verification: DNS/config rollback dry-run.
  - Pass: Router can revert to previous stable landing build in <=15 minutes.

### Post-MVP criteria

- **LAND-PMVP-01**
  - Type: Functional
  - Verification: Localization test set.
  - Pass: At least 2 languages supported without link/content mismatch.

- **LAND-PMVP-02**
  - Type: Observability
  - Verification: Funnel quality report.
  - Pass: Source-to-destination conversion tracking complete for all campaign sources.

---

## `townhall.futarchy.ai` (Governance Lifecycle)

### MVP criteria

- **TH-MVP-01**
  - Type: Functional
  - Verification: End-to-end scenario test.
  - Pass: Proposal list -> proposal detail -> market link journey works for anonymous and connected wallet states.

- **TH-MVP-02**
  - Type: Functional
  - Verification: Proposal status-state matrix test.
  - Pass: Proposal states (`queued/evaluating/settled` or platform equivalents) render consistently in list and detail views.

- **TH-MVP-03**
  - Type: Functional
  - Verification: Cross-link validation.
  - Pass: Every market-linked proposal opens corresponding `markets.futarchy.ai` destination without broken params.

- **TH-MVP-04**
  - Type: Non-functional
  - Verification: API latency test on proposal list/detail.
  - Pass: p95 API response for core reads <= 800ms under agreed test load.

- **TH-MVP-05**
  - Type: Observability
  - Verification: Event + logs audit.
  - Pass: Events exist for proposal list view, detail view, lifecycle transition, and outbound market click.

- **TH-MVP-06**
  - Type: Rollback
  - Verification: Release rollback drill.
  - Pass: Previous build can be restored with schema-compatible reads in <=20 minutes.

### Post-MVP criteria

- **TH-PMVP-01**
  - Type: Functional
  - Verification: Proposal creation workflow test.
  - Pass: Draft -> publish flow with validation and role checks enabled.

- **TH-PMVP-02**
  - Type: Observability
  - Verification: Lifecycle alert test.
  - Pass: Transition failures emit actionable alerts with proposal ID and failure stage.

---

## `fao.futarchy.ai` (FAO Portal)

### MVP criteria

- **FAO-MVP-01**
  - Type: Functional
  - Verification: Wallet read/write smoke.
  - Pass: User can connect wallet and complete at least one core transaction path (buy/sell/ragequit as configured) end-to-end.

- **FAO-MVP-02**
  - Type: Functional
  - Verification: Treasury panel data check.
  - Pass: Treasury metrics load with source timestamp visible and no null/placeholder leakage in normal conditions.

- **FAO-MVP-03**
  - Type: Functional
  - Verification: Quote consistency test.
  - Pass: Pre-submit quote and post-submit receipt stay within defined slippage tolerance bounds.

- **FAO-MVP-04**
  - Type: Non-functional
  - Verification: Error-path test (wrong network, rejected signature, failed tx).
  - Pass: All three error classes produce clear user-facing message + recovery action.

- **FAO-MVP-05**
  - Type: Observability
  - Verification: Transaction funnel telemetry.
  - Pass: `connect_wallet`, `quote_rendered`, `tx_submitted`, `tx_confirmed/failed` events captured with chain + tx hash fields.

- **FAO-MVP-06**
  - Type: Rollback
  - Verification: Feature-flag/cutback test.
  - Pass: Transaction entrypoints can be disabled safely without full-site outage.

### Post-MVP criteria

- **FAO-PMVP-01**
  - Type: Functional
  - Verification: Accessibility audit.
  - Pass: WCAG AA checks pass for keyboard nav + contrast on critical paths.

- **FAO-PMVP-02**
  - Type: Non-functional
  - Verification: Soak test.
  - Pass: 24h no-memory-leak regression in production-like load profile.

---

## `markets.futarchy.ai` (Lean Trading Terminal)

### MVP criteria

- **MK-MVP-01**
  - Type: Functional
  - Verification: Core market journey test.
  - Pass: Market list -> market detail -> trade quote -> trade submit -> post-trade state works on supported wallet/network.

- **MK-MVP-02**
  - Type: Functional
  - Verification: Slippage/min-received contract test.
  - Pass: Trade confirmation always shows expected + minimum received and tx enforces min bound.

- **MK-MVP-03**
  - Type: Functional
  - Verification: Finalized-market behavior test.
  - Pass: Invalid "event probability" display is absent for finalized/closed markets.

- **MK-MVP-04**
  - Type: Functional
  - Verification: Approval-state test.
  - Pass: No duplicate/redundant approval prompts after allowance already sufficient.

- **MK-MVP-05**
  - Type: Non-functional
  - Verification: Chart/data performance test.
  - Pass: Market detail initial data render <= 2.0s p75; chart update jitter within accepted visual threshold.

- **MK-MVP-06**
  - Type: Non-functional
  - Verification: Mobile regression suite.
  - Pass: No critical layout breakage on core trade panel flow across defined mobile viewport set.

- **MK-MVP-07**
  - Type: Observability
  - Verification: Trade funnel telemetry + dependency monitor checks.
  - Pass: Full funnel events present and dependency probes exist for candles + registry + RPC health.

- **MK-MVP-08**
  - Type: Rollback
  - Verification: Kill-switch drill.
  - Pass: Trading actions can be disabled via config/flag in <=5 minutes while read-only market pages remain available.

### Post-MVP criteria

- **MK-PMVP-01**
  - Type: Functional
  - Verification: Advanced helper test.
  - Pass: Trade-assist helper provides deterministic guidance without blocking manual flow.

- **MK-PMVP-02**
  - Type: Observability
  - Verification: Data-quality monitor audit.
  - Pass: Spot/candle mismatch alerts trigger with automatic annotation in ops channel.

---

## Explicit MVP vs Post-MVP scope summary

### MVP mandatory before cutover
- All `*-MVP-*` criteria above
- All global `G-MVP-*` gates

### Post-MVP (planned after stable launch)
- All `*-PMVP-*` criteria above
- All global `G-PMVP-*` gates

---

## Reviewer arbitration needed (if required before sign-off)

1. Confirm exact numeric SLO targets for each surface (availability + latency) to replace placeholder thresholds where policy-dependent.
2. Confirm final mobile device matrix for pass/fail in `MK-MVP-06` and `LAND-MVP-03`.
3. Confirm required time-to-rollback targets if environment constraints differ from proposed times.

## T611 review packet snippets (Round 2)

### Direct snippet — criteria shape (testable + unambiguous)
```md
- **TH-MVP-04**
  - Type: Non-functional
  - Verification: API latency test on proposal list/detail.
  - Pass: p95 API response for core reads <= 800ms under agreed test load.

- **MK-MVP-08**
  - Type: Rollback
  - Verification: Kill-switch drill.
  - Pass: Trading actions can be disabled via config/flag in <=5 minutes while read-only market pages remain available.
```

### Direct snippet — explicit MVP vs Post-MVP split
```md
## Explicit MVP vs Post-MVP scope summary
### MVP mandatory before cutover
- All `*-MVP-*` criteria above
- All global `G-MVP-*` gates

### Post-MVP (planned after stable launch)
- All `*-PMVP-*` criteria above
- All global `G-PMVP-*` gates
```

### Direct snippet — functional/non-functional/observability/rollback present
```md
- Type: Functional
- Type: Non-functional
- Type: Observability
- Type: Rollback
```

### Exact command outputs proving acceptance criteria
```bash
$ python3 - <<'PY'
import re, pathlib
p=pathlib.Path('docs/ops/futarchy-web-redo/meta0/subdomain-acceptance-criteria.md')
text=p.read_text().split('\n## T611 review packet snippets')[0]
ids=re.findall(r'^- \*\*([A-Z-]+\d+)\*\*', text, flags=re.M)
print('criteria_count',len(ids))
types=set(re.findall(r'Type: ([A-Za-z-]+)', text))
print('types',sorted(types))
mvp=len([i for i in ids if '-MVP-' in i or i.startswith('G-MVP-')])
pmvp=len([i for i in ids if '-PMVP-' in i or i.startswith('G-PMVP-')])
print('mvp_count',mvp)
print('pmvp_count',pmvp)
blocks=re.findall(r'^- \*\*([A-Z-]+\d+)\*\*\n(.*?)(?=^- \*\*[A-Z-]+\d+\*\*|^### |^## |\Z)', text, flags=re.M|re.S)
ok=0
for cid,body in blocks:
    if ('Verification:' in body) and ('Pass:' in body): ok+=1
print('criteria_with_verification_and_pass',ok)
for h in ['`futarchy.ai`','`townhall.futarchy.ai`','`fao.futarchy.ai`','`markets.futarchy.ai`']:
    print(h, h in text)
PY
criteria_count 40
types ['Functional', 'Non-functional', 'Observability', 'Rollback']
mvp_count 29
pmvp_count 11
criteria_with_verification_and_pass 40
`futarchy.ai` True
`townhall.futarchy.ai` True
`fao.futarchy.ai` True
`markets.futarchy.ai` True

$ rg -n '^## `futarchy.ai`|^## `townhall.futarchy.ai`|^## `fao.futarchy.ai`|^## `markets.futarchy.ai`|^## Explicit MVP vs Post-MVP scope summary' docs/ops/futarchy-web-redo/meta0/subdomain-acceptance-criteria.md
52:## `futarchy.ai` (Landing / Traffic Router)
88:## `townhall.futarchy.ai` (Governance Lifecycle)
126:## `fao.futarchy.ai` (FAO Portal)
165:## `markets.futarchy.ai` (Lean Trading Terminal)
219:## Explicit MVP vs Post-MVP scope summary
```

