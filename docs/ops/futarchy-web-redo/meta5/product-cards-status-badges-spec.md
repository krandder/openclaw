# WEBREDO-M5-02 — Product Cards + Status Badges Spec

Date: 2026-02-26 UTC  
Task: T692  
Parent: T600 (META-5)

## Objective

Give Townhall/FAO/Markets a shared product card + status badge system that surfaces key signals (health, actionability, staleness) with explicit data contracts, clear loading/error states, and accessible/mobile-first layouts.

---

## 1) Card data contract & status taxonomy

Each product card payload includes:

- `productId`, `source` (`townhall|fao|markets`), `title`, `subtitle`, `description`, `primaryAction`, `secondaryActions[]`
- `statusBadge`: `{statusKey, label, tone, icon, tooltip}` with statuses drawn from the taxonomy below
- `metrics`: `[{label, value, unit, trend, freshnessTimestamp}]` (e.g., liquidity, liquidityChange24h, participants)
- `health`: `{confidenceScore, lastReportedAt, dataSources[]}` to indicate freshness
- `actionFlags`: `ready`, `requiresReview`, `blocked` so UI knows whether to enable interactions
- `accessibility`: `ariaLabel`, `ariaDescribedBy`, `priority` (for screen readers)

### Badge taxonomy

| statusKey | label | tone | description |
|---|---|---|---|
| `healthy` | `Healthy` | green | Data verified/refreshed recently, no manual action needed. |
| `attention` | `Needs attention` | amber | Progress slowed or pending manual review; includes reason tooltip. |
| `blocked` | `Blocked` | red | Automation halted (override guard, dependency outage, disrepancy). |
| `stale` | `Stale` | gray | Data outdated; include `lastReportedAt` and `retry` CTA. |
| `custom` | `Override` | purple | Operator override applied; tooltip notes operatorId + reason. |
| `info` | `Pending` | blue | Awaiting next milestone (e.g., settlement). |

Badges carry `tooltip` explaining the signal, `confidenceScore` (0-1) to express uncertainty, and `sourceReferences` per status update.

---

## 2) Loading / error / degraded states

- **Loading:** card placeholders mimic final dimensions with shimmer; primary action disabled and labeled `Loading…`. Use `aria-busy` so screen readers announce states.
- **Error:** replace card content with a compact error card showing `message`, `errorCode`, `Retry` button, and `Report issue` (opens incident). Error cards show `statusBadge` = `blocked` with tooltip referencing underlying failure (API, dependency). 
- **Degraded:** when confidence <0.4 (old data), the badge automatically switches to `stale` and a secondary message `Data may be outdated` appears; include `Refresh now` CTA throttled (rate limit 30s) to avoid hammering.
- **Partial metadata:** if only metrics failed, still render card with `partialBadge` and `View cached data` link.

---

## 3) Accessibility + mobile requirements

- **Mobile layout:** cards stack (title/status first) and expand on tap to show metrics/actions. Primary action is a raised button, secondary actions collapse into an overflow menu. Status badge sits top-right (or center on tiny screens) with clear tone + icon.
- **Accessibility:** all buttons have descriptive `aria-label`s (`“Open Townhall product card for Market 123”`). Badges include `aria-live=polite` so announcements occur when status changes dynamically. Color/tone combos meet WCAG AA; tile text uses >4.5:1 contrast.
- **Keyboard navigation:** cards are `tabindex=0`, focus shows ring; actions accessible via Enter/Space. When badges change (e.g., stale → healthy), a brief announcement via live region describes change.
- **Performance:** cards lazy-load metrics only when in viewport (intersection observer) but preload status/badge info so top rows render instantly.

---

## 4) Acceptance mapping

- **Card data contract + badge taxonomy:** Section 1 defines payload fields plus detailed badge taxonomy and tooltips.
- **Loading/error/degraded states:** Section 2 spells out shimmer loading, error overlays, degraded banners, and rate-limited refresh calls.
- **Accessibility + mobile:** Section 3 covers stacked mobile layout, ARIA guidance, keyboard/touch requirements, and lazy-loading/performance.

---

## 5) Next steps

1. Implement shared card component using the contract above and ensure all surfaces (Townhall/FAO/Markets) consume the same status badge definitions via shared constants.
2. Wire status updates to telemetry events (`productCard.status.updated`, `productCard.refresh.requested`).
3. Validate mobile stacking + accessibility flows in QA (with screen readers and mobile browsers) before final sign-off.
