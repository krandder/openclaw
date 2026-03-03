# WEBREDO-M5-03 — Dynamic Network/System Status Indicators Spec

Task: T693  
Parent: T600 (META-5)  
Status: Execution-ready  
Date: 2026-03-03  
Owner: coder

## 1) Objective

Define dynamic network/system status indicators for the landing hub with deterministic source precedence, predictable refresh behavior, and incident escalation hooks.

Scope:
- status source hierarchy and refresh intervals,
- stale/failure handling with user-facing messaging,
- escalation integrations for operator workflows.

Non-goals:
- replacing full observability stack,
- exposing low-level diagnostics to all users,
- non-deterministic source arbitration.

---

## 2) Status source hierarchy and refresh intervals (required)

### 2.1 Indicator domains

Status indicators must at minimum include:
- `networkConnectivity`
- `rpcHealth`
- `indexerHealth`
- `quoteEngineHealth`
- `txPipelineHealth`
- `overallSystemHealth`

### 2.2 Canonical status levels

Each domain reports one of:
- `healthy`
- `degraded`
- `critical`
- `unknown`

Severity ordering:
`healthy < degraded < critical < unknown` (unknown treated conservatively for user guidance).

### 2.3 Source precedence hierarchy

For each domain, evaluate sources in deterministic precedence order:
1. authoritative active probe stream (`probe_primary`)
2. signed backend status snapshot (`backend_snapshot`)
3. runtime client observations (`client_runtime`)
4. cached last-known-good (`lkg_cache`)

Rules:
- higher-precedence fresh source overrides lower-precedence sources,
- lower-precedence source may be used only when all higher sources are stale/unavailable,
- mixed-source aggregates must annotate provenance.

### 2.4 Source freshness windows

Freshness TTL by source type:
- `probe_primary`: 10s
- `backend_snapshot`: 30s
- `client_runtime`: 20s
- `lkg_cache`: 120s (after which status becomes `unknown`)

### 2.5 Refresh intervals

Refresh cadence:
- active foreground hub: poll/stream update every 5s for critical domains,
- background tab: 20s minimum cadence,
- manual refresh: immediate forced fetch with rate-limit guard.

Rate limiting:
- max forced refresh: 1 per 3s per client,
- exponential backoff under repeated transport failures.

### 2.6 Aggregate status derivation

Overall status derived from weighted worst-case policy:
- if any critical-path domain is `critical` -> overall `critical`,
- if two or more domains are `degraded` -> overall `degraded`,
- if all available healthy and no stale threshold breach -> overall `healthy`,
- otherwise `unknown`.

Critical-path domains:
`rpcHealth`, `txPipelineHealth`, `quoteEngineHealth`.

### 2.7 Deterministic payload contract

Each status update payload includes:
- `domain`
- `status`
- `sourceType`
- `sourceId`
- `asOf`
- `freshUntil`
- `reasonCode`
- `messageKey`
- `incidentRef` (optional)
- `policyVersion`

---

## 3) Stale/failure behavior and user messaging (required)

### 3.1 Stale behavior policy

When source becomes stale:
- retain last-known status with stale badge until stale grace expires,
- show `asOf` timestamp,
- downgrade confidence tier in UI.

Stale grace expiry:
- after source-specific TTL + grace window, set domain `unknown`.

### 3.2 Failure behavior policy

Failure classes:
- `SOURCE_TIMEOUT`
- `SOURCE_UNREACHABLE`
- `SOURCE_INCONSISTENT`
- `SIGNATURE_INVALID`
- `DATA_SCHEMA_INVALID`

On failure:
1. attempt next precedence source,
2. annotate fallback source in indicator,
3. if no source usable, set domain `unknown`,
4. apply conservative gating for affected high-risk actions.

### 3.3 User messaging requirements

Messaging must be deterministic and keyed by `messageKey`.

Required messaging components:
- concise status summary,
- impact statement (“transactions may be delayed”, “quotes may be stale”),
- recommended user action (`retry`, `wait`, `switch network`, `view details`).

### 3.4 UX constraints

- never represent stale/unknown as healthy,
- avoid color-only signaling (icon + text required),
- persistent banner for `critical` and prolonged `unknown`,
- details panel accessible from all key landing hub routes.

### 3.5 Action gating integration

For degraded/critical/unknown states:
- non-destructive read flows remain available where possible,
- high-risk write flows can be disabled by policy,
- CTA labels reflect status context (`Try again`, `Status unknown`, `System degraded`).

Fail-closed gating rule:
- if any critical-path domain (`rpcHealth|txPipelineHealth|quoteEngineHealth`) is `unknown` beyond its stale grace, execution CTAs must remain disabled until a non-cache source returns healthy/degraded with fresh timestamp.

### 3.6 Recovery behavior

- clear degraded/critical banners only after two consecutive healthy updates from non-cache source,
- on recovery, include “recovered” timestamp and incident linkage if applicable.

---

## 4) Incident escalation hooks (required)

### 4.1 Escalation trigger conditions

Escalation hook fires when any of:
- critical status persists > 3 minutes,
- unknown status persists > 5 minutes for critical-path domain,
- repeated status flapping (>6 transitions/30 min),
- source inconsistency detected across precedence levels.

### 4.2 Escalation hook contract

Emit escalation payload:
- `incidentCandidateId`
- `triggerType`
- `domainsAffected[]`
- `currentStatuses`
- `sourceProvenanceMap`
- `firstSeenAt`
- `lastSeenAt`
- `userImpactLevel`
- `policyVersion`

### 4.3 Integration points

Hooks must support:
- operator incident queue ingestion,
- alerting pipeline (pager/chatops/webhook),
- analytics/event log correlation via shared trace IDs.

### 4.4 Escalation states in UI

When incident hook active:
- show incident state chip (`Investigating`, `Mitigating`, `Resolved`),
- expose incident reference for trust/transparency,
- maintain conservative action gating until incident state permits relaxation.

### 4.5 De-escalation policy

De-escalation allowed when:
- triggering condition no longer true,
- recovery stability window satisfied,
- operator/system acknowledgment recorded.

---

## 5) Auditability and telemetry

Required telemetry events:
- `status_indicator_updated`
- `status_source_fallback_used`
- `status_marked_stale`
- `status_marked_unknown`
- `status_escalation_triggered`
- `status_escalation_cleared`

Required audit fields:
- domain
- previousStatus
- newStatus
- sourceType/sourceId
- reasonCode
- incidentRef
- traceId

---

## 6) Validation scenarios

1. Primary probe stream outage with valid backend snapshot:
   - fallback to snapshot, stale indicator visible.
2. Mixed domain degradation:
   - aggregate status derivation follows weighted worst-case rules.
3. Prolonged unknown in tx pipeline:
   - escalation hook fires and UI shows incident chip.
4. Source inconsistency between probe and snapshot:
   - higher precedence wins, inconsistency recorded and evaluated for escalation.
5. Recovery from critical:
   - status returns healthy only after consecutive healthy confirmations.

---

## 7) Acceptance mapping

- **Status source hierarchy and refresh intervals** → Section 2 defines precedence, freshness windows, refresh cadence, and aggregate derivation.
- **Stale/failure behavior and user messaging** → Section 3 defines stale/failure policies, fallback logic, and deterministic user messaging.
- **Incident escalation hooks** → Section 4 defines escalation triggers, payload contract, integrations, and de-escalation.
