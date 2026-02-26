# WEBREDO-M5-04 — Deep-Linking to Live Markets & Proposals Spec

Date: 2026-02-26 UTC  
Task: T694  
Parent: T600 (META-5)

## Objective

Define the deep-linking strategy from Townhall landing (and related explorers) to live markets/proposals with intent-preserving context, explicit fallback behavior, and attribution/telemetry so every jump carries trust and visibility.

---

## 1) Route contract & context payload

- Each tile/button linking to a live destination uses a deterministic route of the form `https://{targetDomain}/{resourceType}/{resourceId}?origin=townhall&intent={intentId}&backRef={contextId}` where:
  - `resourceType` ∈ {`market`, `proposal`, `settlement`} and `resourceId` is canonical.
  - `intentId` encodes the user goal (`view-market`, `review-resolution`, `funding-request`). Intent precedence follows the Townhall intent map (history > live gap > general browse).
  - `contextId` is `townhall-{proposalId}-{timestamp}` so the destination can show “Back to Townhall” breadcrumbs and reconcile follow-ups.
- Payload also includes optional signed fields via `ctx=<base64(payload)+sig>` for downstream verification; payload fields: `{proposalId, marketId, intentId, originId, userRole, timestampUtc, lastPage}`.
- Townhall caches the payload for 30 seconds to avoid re-signing; repeated clicks reuse the cached token.

---

## 2) Fallback behavior when target unavailable

- If destination responds with HTTP 5xx or DNS failure, the Townhall UI disables the link and replaces it with `Live destination unavailable — retry in 30s` banner plus `Copy deep link` action. Manual copy still includes the deterministic route for later use.
- Failure retries are rate-limited (max once per 30s); after 3 failed attempts the UI shows a modal explaining the outage with a `Notify ops` CTA that pre-fills the failed URL + error details.
- For authenticated deep links, if the destination returns `401/403`, show an inline tooltip `Access denied; request access` linking to the permissions workflow rather than outright blocking the card.
- All failures log `deepLink.failed` telemetry with `statusCode`, `target`, and `intentId`. Successful navigation emits `deepLink.clicked` with correlationId.

---

## 3) Telemetry & attribution

- Each deep link click writes an attribution event containing: `source=townhall`, `sourcePage`, `resourceType`, `resourceId`, `intentId`, `userRole`, `correlationId`, `timestampUtc`. The destination is expected to echo this `correlationId` in its own impressions (`markets.deepLink.viewed`).
- Telemetry also tracks `deepLink.fallback.copy`, `deepLink.retry`, and `deepLink.notifyOps` so we can gauge how often manual fallback flows are used.
- Attribution events include `confidence` (1.0 for signed payload, 0.7 for unsigned fallback) so analytics can weight them appropriately.

---

## 4) Acceptance mapping

- **Route contract + context payload schema:** Section 1 defines deterministic paths, intent encoding, context back references, and signed payloads.  
- **Fallback behavior:** Section 2 explains disabled links, retry limits, modal dialog, and permission handling when targets are unavailable or reject the user.  
- **Telemetry attribution:** Section 3 spells out telemetry events, correlation IDs, and confidence tags for the deep-link journey.

---

## 5) Next steps

1. Implement helper that generates deep link URLs + signed payloads from proposal/market metadata.  
2. Build retry/fallback UI patterns and telemetry hooks for the landing page links.  
3. Coordinate with Markets/FAO destinations to accept the payload and emit linked impressions via `correlationId`.
