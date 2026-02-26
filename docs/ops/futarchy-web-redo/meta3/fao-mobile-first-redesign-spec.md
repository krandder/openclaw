# WEBREDO-M3-11 — FAO Mobile-First Redesign Spec

Date: 2026-02-26 UTC  
Task: T667  
Parent: T598 (META-3)

## Objective

Define mobile-first requirements for FAO panels and transaction flows so small screens deliver conversion clarity: layout behaviors for key breakpoints, optimized conversion funnels, touch-friendly interactions, and strict performance budgets.

---

## 1) Breakpoint-specific layout behavior

- **Tiny phones (≤360px width):** stack everything vertically. Header becomes a compact summary bar with `Status • Amount • Next action`. Tabs collapse into a segmented control at the top; only one primary action button is visible at any time (`Submit`, `Approve`, `View details`). Charts shrink to simplified sparkline cards with an `expand` affordance for details.
- **Small phones (≤480px):** allow two-column collapsed sections. Use accordion panels for timelines/actions so users can expand the detail they need. Sticky footer contains the conversion CTA with `Ready` badge showing data freshness/health.
- **Medium screens (≤768px):** introduce split-view rows where metadata sits above and visualization below; CTAs align horizontally to emphasize conversion steps. Notifications and banners use full-width bars at the top.
- **Large/mobile tablets (>768px):** provide side-by-side summary + detail view but still keep touch-target-friendly spacing (min 48px tap targets). Layout gracefully scales, but all mobile-first constraints (touch, performance) continue to apply.

Layout transitions between breakpoints must be deterministic – e.g., the proposals card always reflows in the same order (summary first, actions second) regardless of screen width.

---

## 2) Conversion-critical flow optimizations

- **Priority funnel:** highlight the primary conversion action per screen (submit/confirm). Use bold CTA colors plus micro-copy referencing the active state (e.g., `Confirm vesting schedule`). Secondary actions collapse under an overflow `More` button to avoid distraction.
- **Action guidance:** show inline assistive copy under CTAs describing what happens next (`“tap once – transaction queued for mining. A retry button appears after 15s.”`). Provide deterministic reconcilers (e.g., `Next action: wait for block or retry`), so users always know the plan. The copy updates dynamically based on state: pre-submit vs pending vs mined.
- **Progressive disclosure:** on mobile, show only the most relevant data by default (summary, balance, CTA). Additional metrics like clocks, approval history, or vesting breakdowns reside in collapsible cards below. Use skeleton loaders only for conversion-critical areas to keep perceived latency low.
- **Conversion metric tracking:** instrument mobile CTAs with `conversion.sourced>` events (includes `screen`, `state`, `intent`). Track completion funnels (start→submit→finalization) and back stacked measurements (scroll to detail, toggle explanation) to ensure the redesign improves clarity without extra steps.

---

## 3) Interaction constraints & performance targets

- **Touch-friendly constraints:** buttons ≥48px, spacing ≥12px between interactive elements, and no hover-only interactions. Draggestures limited to rewinding timeline (swipe vertically) but replaced with tap alternatives because mobile users might be wearing gloves.
- **Interaction limits:** block multi-tap spamming by disabling the primary CTA for 2s after activation and providing tactile feedback (ripple or color change). Any `copy link` or `share` action triggers a small toast rather than full modal.
- **Performance budgets:** initial view load must render primary CTA + summary within ≤1.5s (P95) on a mid-tier mobile device. Subsequent transitions (state updates, accordion expands) should be ≤250ms. Analytics aggregation ensures the `statedata` API responses are cached for 30s with delta updates; the UI shows a `freshness` indicator instead of re-fetching heavy payloads.
- **Offline/resume behavior:** if connectivity drops mid-flow, the CTA indicates `Offline – will resume when network returns`. Background reconnection attempts are rate-limited to once every 10s to conserve battery and avoid duplicate network bursts.
- **Accessibility:** maintain high contrast (WCAG AA) for mobile text/buttons, support screen readers via ARIA labels (`“FAO action button: Confirm vesting”`), and ensure focus rings remain visible. Keyboard navigation still works when mobile device has hardware keyboard (e.g., tablets). All interactions degrade gracefully for reduced-motion settings.

---

## 4) Acceptance mapping

- **Breakpoint-specific layout behavior:** Section 1 describes deterministic stack/accordion rules for tiny/small/medium/large screens and ensures element order stays consistent across sizes.  
- **Conversion-critical flow optimization:** Section 2 prioritizes CTA visibility, inline guidance, progressive disclosure, and funnel tracking to prevent confusion.  
- **Interaction constraints & performance targets:** Section 3 outlines touch-friendly sizing, interaction throttling, performance budgets, offline behavior, and accessibility for non-desktop users.

---

## 5) Next steps

1. Build the mobile-first layouts in the FAO UI kit with breakpoints defined above.  
2. Instrument the conversion funnel events and performance metrics referenced in Section 2/3.  
3. Validate on real devices (emulator + mid-tier Android) to ensure the budgets are met and interactions feel smooth.

Once implemented, the FAO experience will feel native on phones without sacrificing clarity or conversions.