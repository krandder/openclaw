# T612 — Non-Functional Requirements Baseline (META-0)

Date: 2026-03-01 UTC  
Parent: T595  
Source plan: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## 1) Evidence-based starting baseline

Evidence artifacts:
- `docs/ops/recovery/t616-baseline-metrics.json`
- `docs/ops/futarchy-web-redo/meta0/prod-dependency-inventory.md`
- `docs/ops/futarchy-web-redo/meta0/subdomain-acceptance-criteria.md`

Observed 7-day baseline (from `t616-baseline-metrics.json`):
- Incident count: **282 / 7 days**
- Outage-proxy incidents (`agent-crash`, `agent-timeout`, `deploy-failure`, `health-check-fail`, `retry-exhausted`): **72 / 7 days**
- MTTR estimate (rate-limit recovery pair method):
  - median: **34,835s (~9.68h)**
  - mean: **32,516s (~9.03h)**
- Stale exporter/cron incidents: **1**
- Top category concentration: `rate-limit` + `health-check-fail` + `retry-exhausted` dominate operational noise.

Dependency confidence baseline (from T605):
- Candles data dependency confidence: **Red**
- Registry + RPC + wallet integration confidence: **Yellow**
- Monitoring is mostly aggregate, not dependency-specific.

Implication:
- Initial NFR targets must be **numeric and strict**, but rollout should stage from current baseline to target to avoid instant SLO burn.

---

## 2) NFR target model and measurement method

## 2.1 Availability / uptime

### Target levels
- MVP launch target (first 30 days): **99.5% availability** per critical surface (`townhall`, `fao`, `markets`)
- Post-MVP target (after stabilization): **99.9% availability** per critical surface
- Landing (`futarchy.ai`) target:
  - MVP: **99.9%**
  - Post-MVP: **99.95%**

### Error budget (monthly)
- 99.5% => **216 minutes/month**
- 99.9% => **43.2 minutes/month**
- 99.95% => **21.6 minutes/month**

### Measurement method
- SLI: `successful_probe_count / total_probe_count`
- Probe interval: 60s
- Source of truth: uptime probe logs + alert history + deployment events
- Exclusions: planned maintenance windows declared >=24h in advance and tagged in incident stream

---

## 2.2 Latency (user-perceived)

### Global latency targets
- HTML/doc initial response p95: **<= 800ms**
- API core read p95: **<= 900ms**
- Market detail critical data render p75: **<= 2.0s**
- Route transition (client-side) p95: **<= 1.2s**

### Measurement method
- SLI dimensions:
  - `web_route_tti_seconds` (frontend telemetry)
  - `api_handler_duration_ms` (backend telemetry)
  - `market_data_ready_seconds` (page-specific event)
- Collection:
  - RUM events in browser
  - server-side timing metrics
- Aggregation window:
  - hourly for alerting
  - daily for report/SLO rollup

---

## 2.3 Error budget and reliability policy

### Target
- Keep monthly SLO burn rate <= 1.0x budget
- Alert thresholds:
  - fast burn: >10% budget consumed in 1 hour
  - slow burn: >25% budget consumed in 24 hours

### Measurement method
- SLI source: availability + critical API success rate + transaction-success rate
- Burn calculation: rolling windows (1h, 6h, 24h, 30d)

### Policy
- If fast-burn alert fires twice in 24h:
  - freeze non-critical deploys
  - prioritize reliability fixes over feature work until burn normalizes

---

## 2.4 Index freshness (data-plane)

### Targets
- Registry freshness lag (head-to-served): p95 **<= 60s**, max **<= 180s**
- Candles freshness lag (head-to-served): p95 **<= 90s**, max **<= 240s**
- Data gap tolerance:
  - zero missing finalized-state transitions
  - <=0.5% delayed candle intervals per day

### Measurement method
- SLI:
  - `index_lag_seconds_registry`
  - `index_lag_seconds_candles`
  - `missing_transition_count`
  - `delayed_candle_interval_ratio`
- Source: checkpoint/subgraph service metrics + synthetic query probes against `/registry/graphql` and `/candles/graphql`
- Frequency: every 60s probe + 5-minute aggregation

---

## 2.5 Transaction confirmation UX

### Targets
- Wallet connect success rate: **>= 99.0%**
- Quote-to-sign prompt latency p95: **<= 1.5s**
- Submit-to-chain-hash feedback p95: **<= 3.0s**
- Chain-hash-to-confirmation UX update p95: **<= 90s** on supported network baseline
- Duplicate approval prompt rate: **< 0.5%** of eligible trades
- User-facing failed tx with no actionable recovery copy: **0 tolerated**

### Measurement method
- Funnel SLI events:
  - `connect_wallet`
  - `quote_rendered`
  - `sign_prompt_opened`
  - `tx_submitted`
  - `tx_hash_received`
  - `tx_confirmed` / `tx_failed`
  - `approval_prompt_shown`
- Derived ratios and timing deltas computed daily + per-release

---

## 2.6 Operational SLOs

### Targets
- MTTD (critical incident): p95 **<= 5 min**
- MTTA (acknowledgement): p95 **<= 10 min**
- MTTR (critical incident):
  - MVP: median **<= 120 min**
  - Post-MVP: median **<= 60 min**
- Watchdog false-positive alert ratio: **<= 10%**
- Unowned detector count: **0** (all detectors must have owner + backup)

### Measurement method
- Incident lifecycle timestamps (`opened_at`, `detected_at`, `acked_at`, `resolved_at`)
- Detector inventory owner completeness check against `detector-inventory.csv`
- Alert quality sampling (weekly)

---

## 3) Per-surface SLO/SLI proposal

## 3.1 `futarchy.ai` (Landing)

SLIs:
- availability probe success
- LCP p75
- outbound routing click success to child subdomains

SLOs:
- availability >= **99.9%** MVP, **99.95%** post-MVP
- LCP p75 <= **2.5s**
- destination click success >= **99.5%**

---

## 3.2 `townhall.futarchy.ai`

SLIs:
- proposal list/detail API success ratio
- proposal state consistency check pass rate
- cross-link to markets success ratio

SLOs:
- availability >= **99.5%** MVP, **99.9%** post-MVP
- proposal API success >= **99.0%**
- state consistency check >= **99.5%**
- market cross-link success >= **99.5%**

---

## 3.3 `fao.futarchy.ai`

SLIs:
- wallet-connect success
- quote/render success
- tx submit->confirm success
- error-path message completeness

SLOs:
- availability >= **99.5%** MVP, **99.9%** post-MVP
- wallet connect success >= **99.0%**
- quote success >= **99.5%**
- tx flow success (submitted to confirmed or actionable failed state) >= **98.5%**
- missing-actionable-error-copy incidents = **0**

---

## 3.4 `markets.futarchy.ai`

SLIs:
- market list/detail load success
- candles freshness lag
- registry freshness lag
- trade funnel completion
- duplicate approval prompt ratio

SLOs:
- availability >= **99.5%** MVP, **99.9%** post-MVP
- market detail load success >= **99.0%**
- candles freshness p95 <= **90s**
- registry freshness p95 <= **60s**
- trade funnel completion >= **98.5%**
- duplicate approval prompt ratio < **0.5%**

## 3.5 Per-surface measurement cadence and alert windows

To keep per-surface SLO/SLI reporting comparable:
- Evaluation window: **rolling 30 days** for SLO compliance.
- Alert windows:
  - fast burn: **1h**
  - slow burn: **24h**
- Data resolution:
  - probe/event collection every **60s** where technically feasible
  - SLI aggregation every **5m** for dashboards

Per-surface measurement contract:
- `futarchy.ai`
  - Probe: 60s HTTP/TLS synthetic
  - UX telemetry: page-view + LCP RUM samples
  - Alert trigger: availability below 99.9% projected monthly burn

- `townhall.futarchy.ai`
  - Probe: 60s uptime + proposal list/detail synthetic reads
  - Consistency check: lifecycle state matrix validation every 5m
  - Alert trigger: API success <99.0% over rolling 1h

- `fao.futarchy.ai`
  - Probe: 60s uptime + quote endpoint synthetic
  - Funnel telemetry: wallet/quote/submit/confirm events sampled continuously
  - Alert trigger: tx flow success <98.5% over rolling 24h

- `markets.futarchy.ai`
  - Probe: 60s uptime + market detail synthetic
  - Freshness checks: registry/candles lag every 60s
  - Alert trigger: candles lag p95 >90s for 15m OR duplicate-approval ratio >=0.5% daily

---

## 4) Risk of target miss + mitigation

1. **Risk:** data-plane instability (`candles` currently red confidence)
- Miss impact: markets SLO burn and user trust loss
- Mitigation:
  - add dedicated synthetic probes for registry/candles
  - enforce freshness budgets and alert on lag threshold breaches
  - prioritize DA-2/DA-1 hardening work before scale rollout

2. **Risk:** ownership gaps across critical modules
- Miss impact: slower incident response, prolonged MTTR
- Mitigation:
  - mandatory owner + backup for every detector/dependency
  - operational rota and escalation matrix

3. **Risk:** wallet/network integration regressions
- Miss impact: trade failures and abandonment spikes
- Mitigation:
  - shared wallet connector package
  - release-gated regression suite on supported wallets/networks
  - duplicate approval prompt SLI enforced in CI release checks

4. **Risk:** alert noise and weak detector specificity
- Miss impact: alert fatigue, delayed real incident response
- Mitigation:
  - dependency-tagged SLO alerts
  - false-positive budget and weekly tuning
  - detector lifecycle instrumentation (start/resolved link)

5. **Risk:** cutover without rollback readiness
- Miss impact: extended outages during migration
- Mitigation:
  - per-surface rollback drills every release cycle
  - keep read-only mode switch for markets/fao tx surfaces

---

## 5) Rollout plan for NFR adoption

Phase 0 (immediate):
- wire SLIs and dashboards for all metrics above
- assign owners and burn alerts

Phase 1 (MVP readiness):
- enforce MVP SLO thresholds as release gates
- freeze launches when fast-burn triggers repeatedly

Phase 2 (Post-MVP hardening):
- raise to post-MVP SLO targets
- run quarterly game-days and refine error budgets

---

## 6) Acceptance check against T612 requirements

- Numeric targets with measurement method: **Yes** (sections 2 and 3)
- Per-surface SLO/SLI proposal: **Yes** (sections 3 and 3.5)
- Risk of target miss + mitigation: **Yes** (section 4)


