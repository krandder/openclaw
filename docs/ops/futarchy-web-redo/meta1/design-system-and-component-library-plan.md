# WEBREDO-M1-02 — Shared Component Library + Tokenized Design System Plan

Date: 2026-02-28  
Task: T622  
Parent: T596 (META-1)

## Objective

Define and scaffold a shared, token-first design system and component library for all Futarchy web surfaces (`futarchy.ai`, `townhall`, `markets`, `fao`) so that:

- visual consistency is enforced by tokens, not ad hoc CSS,
- behavior and accessibility are standardized at component primitives,
- migration from `interface`/`futarchy-web` can proceed incrementally with low regression risk.

---

## 1) Proposed package scaffold (shared foundation)

Target workspace shape (aligned with META-1 package strategy):

- `packages/design-tokens`
  - canonical token source (JSON/TS)
  - theme bundles (light/dark/high-contrast)
  - generated CSS variables + TS types
- `packages/ui-primitives`
  - low-level accessible primitives (Button, Input, Dialog, Menu, Tooltip, etc.)
  - no app business logic
- `packages/ui-composites`
  - higher-level reusable patterns (TradeFormShell, WalletStatusBanner, TxTimeline, MarketCard, EmptyState)
- `packages/ui-icons`
  - icon set + semantic aliases
- `packages/ui-docs`
  - Storybook/docs with token usage, do/don’t examples, a11y checklist

App integration:
- each app consumes tokens + components via package imports only,
- app-local overrides allowed only through documented extension slots (not direct internal CSS patching).

---

## 2) Token taxonomy (strict)

## 2.1 Color tokens

Levels:

1. **Reference tokens** (raw palette):
   - `ref.color.gray.0..1000`
   - `ref.color.brand.primary.*`
   - `ref.color.success.*`, `warning.*`, `danger.*`, `info.*`

2. **Semantic tokens** (UI intent):
   - surface/background: `sem.color.bg.canvas`, `bg.surface`, `bg.elevated`
   - text: `sem.color.text.primary`, `text.secondary`, `text.muted`, `text.inverse`
   - borders: `sem.color.border.default`, `border.strong`, `border.focus`
   - status: `sem.color.status.success|warning|danger|info`
   - action: `sem.color.action.primary.bg|fg|hover|active|disabled`

3. **Component tokens** (scoped alias):
   - `cmp.button.primary.bg`
   - `cmp.input.border.focus`
   - `cmp.marketCard.outline`

Rules:
- components cannot consume `ref.*` directly,
- app code should consume `cmp.*` or `sem.*` only.

## 2.2 Typography tokens

- families: `tok.font.family.sans`, `mono`, `display`
- sizes: `tok.font.size.2xs..6xl`
- weights: `tok.font.weight.regular|medium|semibold|bold`
- line heights: `tok.font.line.tight|normal|relaxed`
- letter spacing: `tok.font.tracking.tight|normal|wide`

Semantic aliases:
- `sem.type.body.sm|md|lg`
- `sem.type.label.sm|md`
- `sem.type.heading.h1..h6`
- `sem.type.mono.data` (for tx hashes/amount tables)

## 2.3 Spacing + sizing tokens

- spacing scale: `tok.space.0, 1, 2, 3, 4, 6, 8, 10, 12, 16, 20, 24`
- radius scale: `tok.radius.none|xs|sm|md|lg|xl|pill`
- border width: `tok.border.width.0|1|2|3`
- layout widths: `tok.size.container.sm|md|lg|xl|2xl`
- component heights: `tok.size.control.sm|md|lg`

## 2.4 Elevation + layering tokens

- shadows: `tok.elevation.0..5`
- z-index: `tok.z.base|dropdown|sticky|overlay|modal|toast|tooltip`
- backdrop: `tok.backdrop.modal.blur|opacity`

## 2.5 Motion tokens

- duration: `tok.motion.duration.fast|normal|slow`
- easing: `tok.motion.easing.standard|enter|exit|emphasized`
- transitions: `tok.motion.transition.color|transform|opacity`
- reduced motion variant: `tok.motion.reduced.*`

Rules:
- interactive motion defaults to <= 200ms,
- all animations must honor `prefers-reduced-motion`.

---

## 3) Component maturity tiers

## Tier 0 — Foundations (must have before broad migration)

- ThemeProvider
- Box/Stack/Inline layout primitives
- Typography/Text
- Icon wrapper
- FocusRing utility
- VisuallyHidden utility

Criteria:
- 100% tokenized styling
- keyboard + screen-reader baseline
- snapshot + interaction tests in docs.

## Tier 1 — Core controls (first adoption wave)

- Button (all intents/sizes/loading/icon-only)
- Input/Textarea
- Select/Combobox
- Checkbox/Radio/Switch
- Tabs
- Tooltip
- Badge/Tag
- Toast/InlineAlert

Criteria:
- full state matrix (hover/active/focus/disabled/error/loading)
- accessibility contract documented per control
- no app-local forks allowed once adopted.

## Tier 2 — Structural overlays/navigation

- Dialog/Modal
- Drawer
- Popover/Menu
- Dropdown actions
- Header/Nav shell

Criteria:
- robust focus management and escape behavior
- layering/z-index deterministic with tokenized stack.

## Tier 3 — Domain composites (Futarchy-specific)

- WalletConnectPanel
- TxStatusTimeline (approve/sign/submit/confirm/reconcile)
- TradeFormShell
- MarketCard / ProposalCard / OrganizationCard
- Empty/Error/Loading states (skeletons)

Criteria:
- built from Tier 0–2 only
- consume shared tx/error taxonomy contracts from META-1 tasks.

## Tier 4 — High-risk specialized surfaces

- Chart container wrappers + controls
- Position/portfolio tables
- Liquidity/advanced trading actions
- Admin/debug panels

Criteria:
- deterministic formatting and performance budgets validated
- advanced a11y guidance documented.

---

## 4) Adoption strategy (incremental, low-regression)

## Phase A — Tokenization first (no visual redesign yet)

1. Introduce `design-tokens` package.
2. Replace hardcoded values in shared primitives with semantic tokens.
3. Keep legacy class names but map to token variables.

Success metric:
- >=80% of color/spacing/type values token-sourced in shared paths.

## Phase B — Primitive replacement

1. Roll out Tier 0/1 components in new and touched code.
2. Add lint rule: forbid raw hex colors and arbitrary spacing in app code.
3. Add codemods for common class-to-component migrations.

Success metric:
- all new UI uses primitives; legacy code in managed reduction queue.

## Phase C — Composite rollout by app journey

Prioritized journeys:
1. wallet connect + chain state
2. tx lifecycle feedback
3. market/proposal cards and list shells
4. modal/confirmation flows

Success metric:
- no duplicate local implementations for same journey components.

## Phase D — Deprecation + enforcement

- freeze old duplicate components,
- remove legacy style tokens/classes after migration threshold,
- CI blocks usage of deprecated components.

---

## 5) Accessibility baseline requirements (non-negotiable)

Baseline standard:
- WCAG 2.2 AA target for core user flows.

Required checks per component before “ready”:

1. **Keyboard**
   - full operability without pointer,
   - visible focus ring (tokenized) with 3:1 contrast minimum.

2. **Semantics + ARIA**
   - correct role/name/state/value exposure,
   - no redundant/invalid ARIA.

3. **Contrast**
   - text: 4.5:1 minimum (normal), 3:1 (large text/UI graphics),
   - status colors cannot be color-only indicators.

4. **Motion + reduced motion**
   - respect `prefers-reduced-motion`,
   - no required comprehension gated behind animation.

5. **Screen reader UX**
   - logical heading/landmark structure,
   - live-region strategy for tx status updates,
   - dialogs trap focus and restore on close.

6. **Forms/errors**
   - explicit labels and error association (`aria-describedby`),
   - actionable error text (not just “invalid”).

7. **Touch/mobile**
   - minimum 44x44 interaction targets,
   - avoid hover-only affordances.

Gating:
- Tier 1+ components require automated axe checks + manual keyboard pass in Storybook before release.

---

## 6) Governance model

- **Design token owners**: design + frontend platform jointly.
- **Component RFC required** for any new Tier 2+ component.
- **No local forks rule**: app-specific styling via token extension props only.
- **Versioning**: semver with changelog; deprecations carry migration notes and codemods where possible.

---

## 7) Migration risk controls

- Introduce visual regression snapshots for shared components.
- Contract tests for component APIs (prop schema, event semantics).
- Feature-flag app-level rollout for high-impact components (modals, trade forms).
- Rollback plan: package version pin + app-level fallback rendering path during transition.

---

## 8) Definition of done for T622 deliverable

This plan is complete when reviewer confirms:
- token taxonomy is explicit for color/type/spacing/elevation/motion,
- component maturity tiers are defined with adoption ordering,
- accessibility baseline is concrete and enforceable,
- shared-package scaffold is consistent with META-1 architecture direction.
