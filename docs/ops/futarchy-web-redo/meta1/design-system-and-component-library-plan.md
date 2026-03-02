# WEBREDO-M1-02 — Shared Component Library + Tokenized Design System Plan

Date: 2026-03-02  
Task: T622  
Parent: T596 (META-1)  
Status: Execution-ready

## Objective

Define a shared, token-first design system and component library used by all Futarchy web surfaces (`futarchy.ai`, `townhall`, `markets`, `fao`) with:

- strict token governance (no ad-hoc style values),
- component maturity tiers and staged adoption,
- accessibility baseline requirements enforced from Tier 0 onward.

This document defines architecture, taxonomy, governance, and rollout strategy.

---

## 1) Monorepo scaffold and package boundaries

Proposed package layout:

- `packages/design-tokens`
  - source-of-truth token definitions
  - generated CSS variables + typed TS exports
  - theme bundles (`dark`, `light`, `high-contrast`)
- `packages/ui-primitives`
  - low-level accessible primitives (Button, Input, Dialog, etc.)
  - no business logic
- `packages/ui-composites`
  - reusable Futarchy patterns (TxTimeline, WalletBanner, ProposalCard, MarketCard)
- `packages/ui-icons`
  - icon set and semantic aliases
- `packages/ui-docs`
  - Storybook/docs, token explorer, accessibility and usage playbooks

Hard boundary rules:

- app code imports from package public APIs only,
- no app direct import from package internal paths,
- no component consumes raw reference tokens directly (must use semantic/component aliases).

---

## 2) Token taxonomy (strict)

## 2.1 Token levels

1. **Reference tokens** (`ref.*`)
   - raw palette and primitive scales
   - examples:
     - `ref.color.gray.0..1000`
     - `ref.space.0..24`
     - `ref.radius.none..pill`
2. **Semantic tokens** (`sem.*`)
   - intent-level aliases independent of component implementation
   - examples:
     - `sem.color.bg.canvas`
     - `sem.color.text.primary`
     - `sem.type.body.md`
3. **Component tokens** (`cmp.*`)
   - component-specific aliases consumed by implementations
   - examples:
     - `cmp.button.primary.bg`
     - `cmp.input.border.focus`

Consumption policy:

- `ui-primitives`: may use `sem.*` and `cmp.*`
- app code: may use `sem.*`; should not consume `ref.*`
- direct `ref.*` use outside token package is lint-blocked

## 2.2 Color taxonomy

Required groups:

- surfaces/backgrounds (`bg.canvas`, `bg.surface`, `bg.elevated`)
- text (`text.primary`, `text.secondary`, `text.muted`, `text.inverse`)
- borders (`border.default`, `border.strong`, `border.focus`)
- status (`status.success|warning|danger|info`)
- actions (`action.primary|secondary|ghost` state sets)

Each action set must define:

- `bg`, `fg`, `border`, `hover`, `active`, `focus`, `disabled`

## 2.3 Typography taxonomy

Required token groups:

- family: `sans`, `mono`, `display`
- size scale: `2xs` → `6xl`
- weight: `regular`, `medium`, `semibold`, `bold`
- line-height: `tight`, `normal`, `relaxed`
- tracking: `tight`, `normal`, `wide`

Semantic text styles must include at minimum:

- `heading.h1..h6`
- `body.sm|md|lg`
- `label.sm|md`
- `mono.data` (hashes, ids, fixed numeric tables)

## 2.4 Spacing/sizing taxonomy

Required scales:

- spacing: `0,1,2,3,4,6,8,10,12,16,20,24`
- radius: `none,xs,sm,md,lg,xl,pill`
- border widths: `0,1,2,3`
- control heights: `sm,md,lg`
- container widths: `sm,md,lg,xl,2xl`

## 2.5 Elevation and layering taxonomy

Required tokens:

- elevation shadows: `0..5`
- z-index stack: `base,dropdown,sticky,overlay,modal,toast,tooltip`
- backdrop tokens for overlays/modal surfaces

## 2.6 Motion taxonomy

Required groups:

- duration: `fast`, `normal`, `slow`
- easing: `standard`, `enter`, `exit`, `emphasized`
- transition profiles: `color`, `opacity`, `transform`

Motion constraints:

- default interactive transitions <= 200ms
- must honor `prefers-reduced-motion`

---

## 3) Component maturity tiers

## Tier 0 — Foundation primitives (must ship first)

- ThemeProvider
- Box/Stack/Inline layout primitives
- Text/Typography
- FocusRing, VisuallyHidden, Separator

Definition of ready:

- 100% tokenized styles
- keyboard + screen-reader baseline passing
- Storybook docs + state matrix

## Tier 1 — Core controls

- Button, IconButton
- Input, Textarea
- Select/Combobox
- Checkbox/Radio/Switch
- Badge/Tag
- Tooltip
- InlineAlert/Toast

Definition of ready:

- all state permutations (default/hover/focus/active/disabled/error/loading)
- accessibility contract documented
- automated visual + axe checks passing

## Tier 2 — Interaction shells and overlays

- Dialog/Modal
- Drawer
- Popover/Menu
- Tabs
- AppShell/Nav primitives

Definition of ready:

- robust focus management, escape handling, restore-focus behavior
- deterministic z-index behavior via tokens

## Tier 3 — Futarchy domain composites

- WalletConnectPanel
- TxStatusTimeline
- MarketCard
- ProposalCard
- EmptyState/ErrorState/Skeleton patterns

Definition of ready:

- composed only from Tier 0–2
- no business logic side effects
- integration examples for each app surface

## Tier 4 — High-risk specialized composites

- TradeFormShell
- Position and portfolio data tables
- Chart shell wrappers and controls
- Admin/debug surfaces

Definition of ready:

- performance budgets documented
- domain-specific accessibility notes included

---

### 3.1 Maturity state model (within each tier)

Each component in a tier must carry one lifecycle state:

- `draft`
  - API unstable, docs incomplete, not allowed in production app routes.
- `experimental`
  - usable behind feature flags, breaking changes allowed with notice.
- `beta`
  - API mostly stable, migration notes required for any breaking change.
- `stable`
  - production default; requires full accessibility + visual regression + usage docs.
- `deprecated`
  - replacement component linked; CI warning starts immediately and blocks after sunset date.

Promotion rules:

- `draft -> experimental`: token contract complete + Storybook examples present.
- `experimental -> beta`: keyboard and axe baseline pass in CI.
- `beta -> stable`: no open accessibility criticals, no unresolved API review comments, migration guide published.
- `stable -> deprecated`: successor designated + removal timeline announced.

## 4) Adoption strategy

## Phase A — Token baseline rollout

- introduce `packages/design-tokens`
- wire CSS variables into all apps without redesign
- add lint rules to block raw hex/spacing literals in shared code

Success gate:

- >= 80% shared-path styles token-sourced

## Phase B — Primitive-first migration

- adopt Tier 0 + Tier 1 in new and touched code
- publish codemods for common replacements
- begin deprecating duplicate local controls

Success gate:

- no new app-local base controls

## Phase C — Composite migration by user journey

Order:

1. wallet + chain readiness UI
2. tx lifecycle feedback surfaces
3. market/proposal cards and list shells
4. modal/confirm flows

Success gate:

- one canonical implementation per journey component

## Phase D — Enforcement and deprecation

- freeze deprecated components
- CI block deprecated imports
- complete migration scorecard per app

Success gate:

- deprecation allowlist empty for target release baseline

---

## 5) Accessibility baseline requirements (mandatory)

Target baseline: WCAG 2.2 AA for core flows.

Required checks before component promotion:

1. **Keyboard operability**
   - full operation without mouse
   - visible focus indicators (3:1 minimum contrast)
2. **Semantics and ARIA**
   - valid role/name/state/value
   - no invalid or redundant ARIA usage
3. **Contrast**
   - text contrast >= 4.5:1 (normal text)
   - non-text UI indicators >= 3:1
4. **Motion safety**
   - respects reduced-motion preference
5. **Dialog and overlays**
   - focus trap + focus restoration
6. **Forms and error semantics**
   - explicit label association
   - `aria-describedby` error linkage
7. **Touch targets**
   - minimum 44x44 logical px for interactive controls

Gating rule:

- Tier 1+ components cannot be marked `stable` without passing automated axe + manual keyboard pass in docs environment.

---

## 6) Governance and change control

- Token changes require design + frontend platform approval.
- Tier 2+ component additions require RFC.
- Breaking visual/API changes require semver major in package release.
- Each release ships migration notes; codemods where practical.

No-local-forks policy:

- app-specific styling must use extension slots and token overrides,
- direct copy/fork of shared component implementation is disallowed.

---

## 7) Risk controls and quality gates

- visual regression snapshots for all stable primitives/composites
- contract tests for component API invariants
- CI lint rules:
  - block raw design literals in shared packages
  - block `ref.*` usage outside allowed layers
  - block internal-path imports
- rollout can be feature-flagged per app for high-risk components

---

## 8) Delivery milestones for T622

1. approve token taxonomy and naming contracts
2. scaffold package boundaries and docs shell
3. implement Tier 0 foundation and docs
4. implement Tier 1 controls and migration guides
5. begin journey-based composite migration

---

## 9) Acceptance mapping (T622)

- **Token taxonomy (color/type/spacing/elevation/motion)**
  - Covered in Section 2.

- **Component maturity tiers and adoption strategy**
  - Covered in Sections 3 and 4.

- **Accessibility baseline requirements included**
  - Covered in Section 5 with mandatory promotion gates.
