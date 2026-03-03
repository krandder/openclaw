# WEBREDO-M3-10 — FAO System Status Panel Spec (subgraph/rpc/dependency health)

Task: T666  
Parent: T598 (META-3)  
Status: Execution-ready  
Date: 2026-03-03  
Owner: coder

## 1) Objective

Define a user-facing and operator-aware system status panel for FAO that reports core dependency health (RPC, subgraph, pricing/quote services, indexers, and signer paths), communicates degraded-mode behavior clearly, and provides concrete escalation routes.

Goals:
- Normalize dependency health into a deterministic indicator contract.
- Prevent silent degraded behavior in core buy/sell/ragequit/user-balance flows.
- Ensure operators can triage incidents quickly from in-product signals.

Non-goals:
- Replacing external monitoring stack.
- Defining low-level infrastructure alert routing implementation details.

---

## 2) Health indicator contract and thresholds (required)

All dependencies are mapped into a shared indicator model.

### 2.1 Indicator schema

Each dependency status item MUST expose:
- `dependencyId` (rpc_primary, rpc_fallback, subgraph, quote_engine, price_feed, tx_broadcaster)
- `status` (`healthy`, `degraded`, `critical`, `unknown`)
- `latencyP95Ms`
- `errorRate5m`
- `stalenessSeconds`
- `lastSuccessfulAt`
- `source` (probe, runtime_observation, synthetic_check)
- `messageKey` (for deterministic user copy)
- `impactScope` (`reads_only`, `writes_only`, `quotes_only`, `global`)
- `nextCheckEtaSeconds`

### 2.2 Status thresholds

#### Healthy
- `latencyP95Ms <= 1200`
- `errorRate5m < 1%`
- `stalenessSeconds <= 30`

#### Degraded
- Any one of:
  - `1200 < latencyP95Ms <= 3500`
  - `1% <= errorRate5m < 5%`
  - `30 < stalenessSeconds <= 120`

#### Critical
- Any one of:
  - `latencyP95Ms > 3500`
  - `errorRate5m >= 5%`
  - `stalenessSeconds > 120`
  - consecutive probe failures >= 3

#### Unknown
- No fresh telemetry sample in 2 minutes.

### 2.3 Aggregate panel status

Panel-wide status is derived by worst-of with dependency weighting:
- Critical dependencies: rpc_primary, subgraph, tx_broadcaster.
- Warning-only dependencies: price_feed, quote_engine (unless action requires them).

Rules:
- Any critical in a critical dependency => panel `critical`.
- Two or more degraded critical dependencies => panel `critical`.
- Any degraded critical dependency => panel `degraded`.
- Otherwise healthy if all healthy.

### 2.4 Display contract

For each indicator show:
- color + text token (not color-only),
- last update timestamp,
- short reason,
- impact statement (“quotes may be stale”, “writes paused”, etc.).

---

## 3) Degraded mode UX behavior (required)

### 3.1 Global behavior

When panel state is degraded/critical:
- Show persistent inline banner in affected flows.
- Keep panel accessible from every FAO transactional view.
- Freeze optimistic assumptions; require explicit user confirmation for risky actions.

### 3.2 Action-level gating

#### Buy/Sell/Ragequit quote flows
- If quote_engine degraded: allow quote with warning + freshness timestamp.
- If quote_engine critical: disable execute CTA; allow retry and fallback quote source if available.

#### Write actions (approval/submit)
- If tx_broadcaster or rpc critical: disable submission CTA.
- If tx_broadcaster or rpc unknown: disable submission CTA (fail-closed until health revalidated).
- If rpc degraded: allow with “network may delay confirmation” warning and post-submit monitoring.

#### Balance/holdings reads
- If subgraph degraded: show stale marker + explicit “as of” timestamp.
- If subgraph critical and chain reads available: fallback to on-chain read path with slower UX note.

### 3.3 Copy and trust constraints

- Never show “success” language when dependency is critical.
- Never hide staleness; timestamps are mandatory.
- Avoid vague copy (“some issues”); use deterministic message keys.

### 3.4 Retry model

- User-visible retry button for each failed dependency.
- Retry cooldown: 5s escalating to 20s with jitter for repeated failures.
- Preserve user draft/input during retries.

---

## 4) Escalation paths for operators (required)

### 4.1 Escalation trigger policy

Escalation required when:
- panel remains `critical` > 3 minutes,
- write path blocked > 2 minutes,
- stale data (`stalenessSeconds > 300`) in holdings/quotes,
- repeated degraded oscillation (>5 transitions/hour).

### 4.2 Operator actions from panel

Panel must provide operator-only controls/links:
- open incident runbook (`runbook://fao/system-status`)
- open dependency diagnostics dashboard
- copy incident context payload (dependency states + timestamps)
- mark incident acknowledged (with actor + reason)

### 4.3 Escalation payload contract

Escalation payload includes:
- panel aggregate status
- failing dependencies and threshold breaches
- recent state transitions (last 30 minutes)
- current user-impact level (read-only degraded, write-blocked, full outage)
- correlation IDs for recent failed actions

### 4.4 User-safe operator guardrails

- Operator actions cannot silently re-enable blocked user writes.
- Any override requires second confirmation and explicit audit reason.
- Overrides auto-expire after configured TTL (default 15 minutes).

---

## 5) Accessibility and resilience requirements

- Status changes announced via polite ARIA live region.
- Keyboard focus management for banner-to-panel navigation.
- Screen-reader text includes dependency name + state + impact.
- Reduced-motion mode for status transitions.

Resilience:
- Panel data fetch failure must degrade to cached last-known status with stale badge.
- Cache TTL displayed to user.

---

## 6) Telemetry and audit

Track events:
- `status_panel_viewed`
- `status_panel_dependency_changed`
- `status_panel_retry_clicked`
- `status_panel_operator_escalation_opened`
- `status_panel_override_attempted`

Audit fields:
- actor role (user/operator)
- dependency set and states
- before/after aggregate status
- escalation ID / incident ID

---

## 7) Validation scenarios

1. Subgraph degraded, RPC healthy:
   - reads show stale markers, writes remain available.
2. RPC critical:
   - write CTAs disabled, escalation trigger active.
3. Quote engine unknown:
   - fallback path shown; execute blocked if no trusted quote.
4. Recovery from critical to healthy:
   - banner removed only after two consecutive healthy checks.

---

## 8) Acceptance mapping

- **Health indicator contract and thresholds** → Section 2 defines schema, thresholds, and aggregate logic.
- **Degraded mode UX behavior** → Section 3 defines deterministic user-facing degraded behavior and gating.
- **Escalation paths for operators** → Section 4 defines trigger policy, operator actions, and escalation payload.
