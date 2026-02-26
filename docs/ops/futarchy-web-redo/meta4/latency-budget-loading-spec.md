# T687 — Latency Budget + Skeleton Loading Strategy Spec

Date: 2026-02-26 UTC  
Parent: T599 (META-4)

## Objective
Define latency budgets and loading behavior for critical market workflows on `markets.futarchy.ai` to optimize speed-to-trade while preserving clarity under degraded conditions.

This spec defines:
- latency budget targets by view/action
- skeleton/loading/fallback rules
- monitoring metrics and launch thresholds

---

## 1) Scope: critical workflows

In-scope user workflows:
1. market list initial load
2. list -> market detail transition
3. market detail trade panel readiness
4. order preflight (quote/validation)
5. order submit confirmation feedback
6. positions page load

Out-of-scope:
- non-critical static pages
- historical analytics deep reports

---

## 2) Latency budget model

## 2.1 Percentile policy

Budget targets defined at:
- p50 (typical)
- p95 (reliable worst-case target)
- p99 (guardrail)

Interpretation:
- p95 is release gate target
- p99 is alert threshold, not default hard-block (unless safety-critical)

## 2.2 End-to-end budget allocation

For each workflow, define:
- network/API budget
- processing/aggregation budget
- render/hydration budget
- interaction-ready budget

Total must stay within workflow p95 target.

---

## 3) Budget targets by view/action

## 3.1 Market list (`/markets`)

- first meaningful paint:
  - p50 <= 700ms
  - p95 <= 1500ms
  - p99 <= 2200ms
- list data hydration complete:
  - p95 <= 1800ms

## 3.2 List -> detail (`/markets/:marketId`)

- route transition to visible shell:
  - p95 <= 400ms
- detail key data loaded:
  - p95 <= 900ms
- full primary modules ready:
  - p95 <= 1300ms

## 3.3 Trade panel readiness (connected user)

- trade module interactive after detail open:
  - p95 <= 500ms
  - p99 <= 900ms

## 3.4 Quote/preflight latency

- quote fetch + validation response:
  - p50 <= 350ms
  - p95 <= 900ms
  - p99 <= 1500ms

## 3.5 Submit-to-feedback latency

- submit click -> user receives deterministic status (pending/sent/failed):
  - p95 <= 1200ms
- submit click -> final confirmed state (where fast path available):
  - p95 <= 4000ms (network dependent)

## 3.6 Positions (`/positions`)

- first meaningful paint:
  - p95 <= 1200ms
- positions data completion:
  - p95 <= 1600ms

---

## 4) Skeleton loading strategy

## 4.1 Skeleton principles

1. Skeleton shape must mirror final layout to reduce CLS/visual jump.
2. Use progressive reveal: show shell immediately, replace section-by-section.
3. Avoid spinner-only full-page patterns for primary views.
4. Skeletons should appear only when expected load > 120ms; below that, avoid flash.

## 4.2 Per-view skeleton rules

### `/markets`
- show row/card skeleton placeholders with fixed geometry
- allow filter bar interaction early
- stale cached rows may render first with “refreshing” chip

### `/markets/:marketId`
- render header shell immediately (title placeholder + state chip placeholder)
- trade panel skeleton distinct from risk/status modules
- risk/status placeholders must remain visible even if delayed

### `/positions`
- render portfolio summary skeleton + row skeleton list
- partial positions data can stream incrementally

## 4.3 Skeleton timeout to fallback states

If data section exceeds timeout budget:
- at 2s: show section-level “still loading” contextual note
- at 4s: convert to fallback card with retry action
- at 8s: escalate to degraded banner + status link

---

## 5) Fallback and degraded behavior rules

Fallback states:
- `loading-delayed`
- `partial-data`
- `stale-data`
- `service-degraded`
- `service-unavailable`

Rules:
1. Never show blank critical modules after skeleton timeout.
2. If quote service delayed, disable submit CTA with explicit reason.
3. If only secondary modules fail (history panel), keep primary trade workflow available.
4. If risk/status module unavailable, trading may be restricted per policy.

User messaging requirements:
- include what is affected
- include whether trading is safe/allowed
- include retry/status link

---

## 6) Monitoring metrics

Required frontend metrics:
- route transition duration
- first contentful section time by view
- trade panel interactive time
- skeleton display duration distribution
- fallback state entry rate
- user retry click rate

Required backend/service metrics:
- API p50/p95/p99 per critical endpoint
- quote service latency and timeout rate
- dependency freshness lag
- error-rate by workflow step

Composite SLO metrics:
- `speed_to_trade_p95` (list->detail->trade interactive)
- `quote_ready_p95`
- `submit_feedback_p95`

---

## 7) Launch thresholds and gating

## 7.1 Pre-launch gate thresholds

Must pass during canary validation window:
- market list FMP p95 <= 1.5s
- detail key data p95 <= 0.9s
- trade panel interactive p95 <= 0.5s
- quote latency p95 <= 0.9s
- fallback entry rate < 2% of critical sessions

## 7.2 Canary progression thresholds

Do not increase canary traffic if either:
- any critical p95 metric exceeds budget by >15%
- fallback entry rate exceeds 3% for 10 min
- service-unavailable state appears in >0.5% sessions

## 7.3 Full-launch thresholds

Proceed to 100% only when:
- all critical p95 metrics pass for >=60 min
- no sustained degraded mode >10 min
- no unresolved Sev-1/Sev-2 tied to latency/loading stack

---

## 8) Alerting and escalation

Alert levels:
- warning: p95 budget breach >10% for 5 min
- high: p95 breach >20% or fallback rate >3% for 10 min
- critical: service-unavailable >0.5% sessions or trade panel interactive p95 >1.5s sustained

Escalation actions:
1. warning -> notify frontend/backend on-call
2. high -> freeze canary progression, start incident triage
3. critical -> rollback/traffic reduction decision per release policy

---

## 9) Instrumentation and traceability

All critical actions must emit correlation IDs to connect:
- route transition
- API request chain
- skeleton/fallback state transitions
- user-visible error states

Required event keys:
- `LAT_ROUTE_START`
- `LAT_SECTION_READY`
- `LAT_TRADE_INTERACTIVE`
- `LAT_SKELETON_TIMEOUT`
- `LAT_FALLBACK_ENTERED`
- `LAT_RECOVERED`

---

## 10) QA validation checklist

1. verify budgets measured in synthetic + real-user monitoring
2. verify skeleton geometry alignment and no major layout shift
3. verify timeout transitions at 2s/4s/8s thresholds
4. verify fallback messaging clarity and retry/status links
5. verify canary gate alarms trigger at defined thresholds

---

## 11) Acceptance check for T687

- Budget targets by view/action: **Yes** (section 3)
- Skeleton/fallback rules: **Yes** (sections 4 and 5)
- Monitoring metrics and launch thresholds: **Yes** (sections 6 and 7)
