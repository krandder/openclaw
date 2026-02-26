# WEBREDO-M2-15 — Cross-linking to Markets Terminal Spec

Date: 2026-02-26 UTC  
Task: T653  
Parent: T597 (META-2)

## Objective

Define deterministic cross-linking from Townhall into `markets.futarchy.ai`, ensuring every navigation carries precise context (proposal + market) with fallbacks for downtime, consistent attribution, and telemetry hooks for tracking conversions.

---

## 1) Route contract & payload schema

### 1.1 Deterministic routing

- Townhall pages that expose clickable outcomes/markets (proposal list, detail timeline, resolution panel) emit a `Townhall→Markets` cross-link rendered as a pill/button labeled `Open in Markets Terminal`.
- Every link uses the canonical route `/market/{marketId}/origin/{originId}` where:
  - `marketId` is the Markets terminal identifier for the linked market (never the Townhall proposal ID except when markets and proposals share IDs).
  - `originId` is `townhall-{proposalId}` to record context.
- Links open in a new tab by default with `target=_blank` and `rel=noopener noreferrer`. The Townhall keeps `originRef` in the client state so it can rehydrate the context if the user returns and needs guidance.
- When multiple markets apply (multi-outcome/multi-market proposals), the selector defaults to the canonical market (per T644 timeline) and surfaces a dropdown to choose alternate markets; selecting a market re-computes the route deterministically.

### 1.2 Context payload

Every link also sends a signed payload via query params or hashed token to populate the Markets terminal’s `executionContext`. The payload schema is:

```
{
  proposalId,
  marketId,
  marketSymbol,
  resolvedState (if settled),
  activeOutcomeId,
  userRole (operator/moderator/auditor),
  originId: `townhall-${proposalId}`,
  timestampUtc,
  correlationId (shared across telemetry)
}
```

- The payload is HMAC-signed using the shared gateway secret and appended as `ctx=<base64(payload)+signature>` so Markets can trust the context. Townhall caches the payload for 30s to permit retries without re-signing.
- Markets uses the payload to pre-select the correct scenario, highlight the relevant proposal/market, and display an `origin badge` (e.g., `Townhall → Resolution #123`) so downstream users know where they came from.

---

## 2) Fallback strategy when Markets unavailable

- When the Markets terminal is unreachable (HTTP 502/503 or DNS fail) the Townhall cross-link button disables, and the tooltip updates to `Markets terminal unavailable (retry in 30s)`. The UI still renders but adds a `Retry` inline button that checks destination health when clicked.
- If the failure persists, a modal appears after three retry attempts: message explains the outage, shows the last attempted URL (for manual navigation), and offers two options: `Notify markets ops` (opens incident workflow) and `Copy direct link` (without signed payload) so users can try later.
- All cross-link attempts log health status; repeated failures (>5 within 10 minutes) trigger a banner at the top of the Townhall page warning that Markets integration is degraded.
- For automated workflows (APIs/integrations), Townhall exposes a `/townhall/markets-link/health` endpoint that returns `ok`, `degraded`, `down`, along with `retryAfterSec`. Consumers can show cached data if Markets is down.

---

## 3) Attribution & telemetry

### 3.1 Attribution

- Each link click writes a cross-service attribution event with fields:
  - `source`: `townhall`, `sourcePageId`, `proposalId`, `eventId`
  - `destination`: `markets`, `marketId`
  - `userRole`, `userId` (if authenticated), `timestampUtc`
  - `correlationId` (matches the payload) so both Townhall and Markets can join on the same journey.
- Markets, upon receiving the context payload, emits a linked impression event that references the same `correlationId` and records `originId`, `originPage`, `originTimestamp`. This ensures the downstream execution journey is traceable.
- The Townhall UI displays a small `source badge` next to the link (e.g., `via Townhall`) that connects to `docs/ops/futarchy-web-redo/meta2/t597-meta2-townhall-governance-lifecycle-plan.md` to explain how to retrace decisions.

### 3.2 Telemetry hooks

- Events emitted:
  - `crosslink.markets.rendered`
  - `crosslink.markets.clicked`
  - `crosslink.markets.failed` (includes HTTP status and error domain)
  - `crosslink.markets.error.retry`
  - `crosslink.markets.healthy`
- KPI tracking:
  - click-through rate (Townhall proposals → Markets views)
  - redemption time (time between Townhall click and Markets page ready)
  - failure rate (timeouts/503) per 10-minute window with alert threshold at 5%.
- All telemetry respects user privacy by stripping PII, only keeping pseudonymous IDs when necessary for correlation.

---

## 4) Acceptance mapping

- **Route contracts and context payload schema**: section 1 defines deterministic routing and signed payload schema with correlation IDs.
- **Fallback when destination unavailable**: section 2 covers disabled states, retry modal, banner escalation, and health endpoints.
- **Attribution + telemetry requirements**: section 3 spells out the attribution data and telemetry events/KPIs.
