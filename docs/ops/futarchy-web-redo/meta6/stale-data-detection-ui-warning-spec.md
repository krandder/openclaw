# T704 — Stale-Data Detection + UI Warning Spec

Date: 2026-02-27 UTC  
Task: T704  
Parent: T601 (META-6)

## Objective

Define stale-data detection logic and user-facing warning behavior across affected Futarchy surfaces, including threshold policy by data type, warning severity states, and suppression/acknowledgement controls.

---

## 1) Scope and goals

In scope surfaces:
- landing trust/status modules,
- Townhall proposal/evaluation views,
- FAO treasury/sale state views,
- Markets list/detail/trade panels,
- shared status indicators.

Goals:
1. detect stale data deterministically,
2. show warnings before stale data causes user mistakes,
3. preserve usability with bounded suppression behavior,
4. maintain auditability of stale-state transitions and user acknowledgements.

---

## 2) Staleness thresholds by data type

## 2.1 Detection primitives

Each payload must carry:
- `sourceTimestamp` (when source value was produced),
- `ingestedAt` (when platform received it),
- optional `freshnessSlaMs` (type-specific override),
- `dataType` classification.

Computed values:
- `ageMs = now - sourceTimestamp`
- `ingestLagMs = ingestedAt - sourceTimestamp`

Staleness evaluation uses `ageMs` as primary and `ingestLagMs` as diagnostic signal.

## 2.2 Threshold matrix (default)

1. **Realtime trading-critical data** (quotes, best bid/ask, market depth)
- warning threshold: > 3s
- high threshold: > 8s
- critical threshold: > 15s

2. **Chain confirmation/finality indicators**
- warning: > 10s
- high: > 30s
- critical: > 60s

3. **Portfolio/position summaries**
- warning: > 30s
- high: > 90s
- critical: > 180s

4. **Governance proposal status/evaluation metrics**
- warning: > 60s
- high: > 5m
- critical: > 15m

5. **Treasury balance/non-trading analytics panels**
- warning: > 2m
- high: > 10m
- critical: > 30m

6. **Informational/supporting content** (docs links, static metadata)
- warning: > 24h
- high: > 72h
- critical: > 7d

## 2.3 Override policy

- thresholds may be tightened per route/module but not loosened for trading-critical data without explicit approval.
- route-level overrides must be versioned and linked to owning team.

---

## 3) Warning UX states and severity levels

## 3.1 Severity model

Severity levels:
- `info` (early stale warning)
- `warning` (user action caution required)
- `high` (strong caution; action may be limited)
- `critical` (safety lock or hard restriction)

Severity mapping is based on threshold tier and data criticality class.

## 3.2 UI state behavior by severity

1. **info**
- subtle inline freshness note,
- show “last updated” timestamp,
- no action blocking.

2. **warning**
- visible module banner/chip,
- include refresh CTA,
- caution copy near affected controls.

3. **high**
- high-contrast warning banner,
- affected action controls may be disabled or require explicit confirm,
- route-level warning icon appears in header/status strip.

4. **critical**
- blocking warning state for unsafe actions,
- disable write/trade actions where stale data risks incorrect execution,
- provide status page and retry/reconnect guidance.

## 3.3 Copy requirements

Every warning must include:
- what is stale (data category),
- staleness age (“updated 42s ago”),
- user impact (“prices may be outdated”),
- expected behavior/next step (refresh/wait/status link).

Avoid ambiguous copy like “something went wrong” for stale-data states.

---

## 4) Suppression and acknowledgement policy

## 4.1 Suppression principles

- suppression is allowed for low-impact repeated warnings to reduce fatigue,
- suppression is not allowed for critical stale states that affect safety-sensitive actions,
- suppression scope must be bounded by user/session/time.

## 4.2 Allowed suppression behavior

`info` / `warning` severities:
- user may dismiss module-level warning for current session,
- auto-reappear after TTL expiry or severity escalation,
- dismissal tracked with event metadata.

`high` severity:
- dismiss allowed only if actions remain read-only,
- warning badge remains visible in persistent status area.

`critical` severity:
- no full suppression,
- only “acknowledge and view details” allowed,
- blocking state persists until freshness recovers below threshold.

## 4.3 Acknowledgement recording

Record on acknowledge/dismiss:
- user/session id,
- route/module,
- severity,
- data type,
- ageMs at acknowledgement,
- action taken (`dismissed`, `acknowledged`, `opened_status`).

## 4.4 Re-alert policy

Re-alert triggers:
- severity escalation,
- stale age increases past next threshold tier,
- user re-enters affected route after suppression TTL,
- different critical data type becomes stale.

---

## 5) Safety and action gating

Rules:
1. if stale severity is `critical` for trading-critical data, disable trade/submit controls.
2. if stale severity is `high` for quote or risk feeds, require explicit user revalidation before submit.
3. read-only views may remain accessible with prominent stale indicators.
4. stale-state gating must be enforced server-side for safety-critical writes in addition to client UI controls.

---

## 6) Telemetry and operational hooks

Track:
- stale-state entry rate by data type and route,
- severity distribution over time,
- warning dismissal/acknowledgement rates,
- blocked-action counts due to stale critical state,
- time-to-recovery per stale incident.

Alerting suggestions:
- sustained critical stale state > 2 min on trading-critical data => high-priority incident alert,
- stale-state entry spike > baseline x3 => warning alert,
- repeated suppressions with no recovery => operator investigation alert.

---

## 7) QA checklist

1. verify threshold matrix applied per data type correctly
2. verify severity transitions at exact threshold boundaries
3. verify warning UI state and copy per severity
4. verify suppression and re-alert behavior by severity policy
5. verify critical stale states block unsafe actions
6. verify telemetry events emitted for detection, dismissal, acknowledgement, recovery

---

## 8) Acceptance mapping (T704)

- **Staleness thresholds by data type**
  - Covered in section 2

- **Warning UX states and severity levels**
  - Covered in section 3

- **Suppression/acknowledgement policy**
  - Covered in section 4
