# WEBREDO-M2-16 — Cross-linking to FAO Treasury Context Spec

Date: 2026-02-26 UTC  
Task: T654  
Parent: T597 (META-2)

## Objective

Describe deterministic Townhall → FAO treasury cross-links so every navigation carries precise intent (proposal/market + treasury goal), respects FAO permissions, and degrades gracefully when the destination or entitlement is unavailable.

---

## 1) Route contract and context mapping

### 1.1 Deterministic route

- Townhall contexts that require treasury insights (proposal detail, resolution outcomes, treasury panel) render a `View in FAO Treasury` action. Every link targets `/treasury/market/{marketId}/proposal/{proposalId}` on `fao.futarchy.ai`.
- The route includes query params `origin=townhall`, `originProposal={proposalId}`, and `intent={intentId}` where `intentId` encodes the operator job (e.g., `settlement-review`, `budget-allocation`, `dispute-resolution`). Routing is deterministic: when multiple intents apply, Townhall picks the highest-priority intent per T644 timeline (settlement > dispute > funding).
- Links open in a new tab/window (`target=_blank`, `rel="noopener noreferrer"`). A shared `correlationId` is appended to allow downstream FAO telemetry to join the journey.

### 1.2 Context payload

- Each link carries an optional signed payload via `ctx=<base64(payload)+signature>` so FAO can prehydrate the treasury view. Payload fields:
  - `proposalId`, `marketId`, `intentId`, `resolvedAt`, `outcomeId`, `originId: townhall-{proposalId}`, `userRole`, `timestampUtc`, `correlationId`.
  - `fundingRequestId` when the link stems from a treasury request (e.g., budget redistribution) and `entitlementLevel` (operator, reviewer, auditor).
- Payloads are HMAC-signed using the shared cross-domain secret and cached for 30 seconds; the link reuses the cached token until expiry to avoid re-signing.
- FAO uses the payload to highlight the matching treasury item, attach the origin badge (`Townhall → Treasury`), and surface the `intent` explanation to the operator (matching T597 governance lifecycle).

---

## 2) Permission-aware behavior

- Before rendering a `View in FAO Treasury` action, Townhall verifies the current user has the required entitlement. Townhall queries the `permissions` cache for privileges such as `treasury.view`, `treasury.adjust`, and `treasury.audit`. If missing, the button is disabled and a tooltip explains the missing permission and links to the access request workflow.
- If the user lacks permission but a higher-level role (e.g., operator) has already opened FAO for this proposal, Townhall can show a `Request escalation` button that notifies FAO admins and provides the same route contract once approval arrives.
- For `intent=budget-allocation` links, the button also shows the funding bucket status (e.g., `insufficient balance` or `ready to allocate`). Clicking the link under insufficient funds opens a modal explaining why FAO will refuse the action (no extra navigation occurs).

---

## 3) Error and fallback handling

- If FAO responds with an unavailable status (502/503/dns), Townhall disables the link and replaces it with a `Retry` pill. After three retries within 5 minutes fail, the UI surfaces a banner `FAO Treasury unavailable` with a `Copy link` and `Notify ops` actions.
- When the intent payload cannot be verified (signature mismatch or expired context), the cross-link falls back to a non-signed `https://fao.futarchy.ai/entrance` page with the relevant IDs appended for manual lookup. The user sees a warning tooltip: "Context could not be verified; please re-open from FAO home." This fallback still preserves the deterministic route (proposal + intent) so the operator can easily reconstruct context.
- For integrations (APIs/automation), Townhall exposes `/townhall/fao-link/health` returning `ok`, `degraded`, or `down` plus `retryAfterSec`. Consumers can disable auto-navigation when FAO is down.
- All cross-link failures emit `crosslink.fao.failed` telemetry with `statusCode`, `errorDomain`, and `intentId`. Success emits `crosslink.fao.clicked` with route and permission details.

---

## 4) Acceptance mapping

- **Route contracts and context mapping:** Section 1 defines deterministic routes, intent mapping, and signed payload schema with correlation IDs.
- **Permission-aware link behavior:** Section 2 explains entitlement checks, disabled states, escalation requests, and pre-click intent cues.
- **Error/fallback handling:** Section 3 covers destination health retries, fallback navigation, health endpoint, and telemetry for failures.
