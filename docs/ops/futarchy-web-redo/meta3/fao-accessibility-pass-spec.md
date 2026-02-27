# WEBREDO-M3-12 — FAO Accessibility Pass Spec (Keyboard / Screen Reader / Contrast)

Date: 2026-02-26 UTC  
Task: T668  
Parent: T598 (META-3)

## Objective

Define accessibility requirements and enforcement gates for FAO so all critical flows are operable by keyboard, understandable by screen readers, and compliant with color contrast expectations before release.

---

## 1) Scope and conformance target

In scope:
- FAO web application surfaces under META-3
- Core user journeys: wallet connect, quoting, transaction confirmation, treasury/system status views, activity history
- Shared design-system components used by those journeys

Conformance target:
- **WCAG 2.2 Level AA** baseline
- Platform expectations: desktop + mobile web
- Assistive technology baseline: screen reader support and keyboard-only operation

Out of scope:
- PDF exports and external third-party sites outside product control (must still be labeled as external)

---

## 2) WCAG-aligned acceptance criteria

## 2.1 Keyboard navigation (Operable)

Required criteria (mapped to WCAG):
- All interactive controls reachable and operable via keyboard only (**2.1.1 Keyboard**)
- No keyboard trap in modals/drawers/popovers (**2.1.2 No Keyboard Trap**)
- Focus indicator always visible and meets minimum contrast against adjacent colors (**2.4.7 Focus Visible**, **2.4.11 Focus Appearance (Minimum)**)
- Tab order follows visual/logical order through page regions and dialog stacks (**2.4.3 Focus Order**)
- Repeated blocks support skip links or landmark navigation (**2.4.1 Bypass Blocks**)
- Drag/gesture-only interactions provide non-pointer alternatives (**2.5.1 Pointer Gestures**, **2.5.7 Dragging Movements**)
- Target sizes for core controls meet minimum dimensions where practical (**2.5.8 Target Size (Minimum)**)

Pass condition:
- 100% of critical-path actions can be completed without mouse/touch.

## 2.2 Screen reader semantics (Perceivable + Understandable)

Required criteria:
- Pages and dialogs have unique, descriptive titles/names (**2.4.2 Page Titled**, **4.1.2 Name, Role, Value**)
- Form fields expose programmatic labels, help text, and error associations (**1.3.1 Info and Relationships**, **3.3.1 Error Identification**, **3.3.2 Labels or Instructions**, **3.3.3 Error Suggestion**)
- Status updates (quote refreshed, tx submitted/mined/finalized, degraded mode) announce through appropriate live regions (**4.1.3 Status Messages**)
- Headings and landmarks reflect visual hierarchy for quick navigation (**1.3.1**, **2.4.6 Headings and Labels**)
- Icon-only buttons have accessible names; decorative icons hidden from SR output (**1.1.1 Non-text Content**, **4.1.2**)
- Data tables provide proper header associations and summary context (**1.3.1**)

Pass condition:
- Critical flows are understandable end-to-end in NVDA/VoiceOver with no unlabeled controls or silent state changes.

## 2.3 Contrast and visual distinguishability (Perceivable)

Required criteria:
- Body text contrast >= 4.5:1; large text >= 3:1 (**1.4.3 Contrast (Minimum)**)
- UI components and focus indicators contrast >= 3:1 against adjacent colors (**1.4.11 Non-text Contrast**, **2.4.11 Focus Appearance**)
- Information is not conveyed by color alone; include icons/text patterns (**1.4.1 Use of Color**)
- Status/severity chips preserve distinction in high-contrast and grayscale scenarios

Pass condition:
- No AA contrast failures in theme variants (light/dark) for text, controls, and state indicators.

---

## 3) Accessibility test checklist (required for each release)

## 3.1 Keyboard checklist

- Can tab from browser chrome into app and reach skip link
- Can navigate header/sidebar/main content/footer in logical order
- Can open/close modal with keyboard (Enter/Space/Escape) and return focus to invoker
- Can operate dropdown/select/date controls with keyboard equivalents
- Can complete wallet connect and transaction confirmation flow via keyboard only
- Can trigger and dismiss toast/alert regions without losing focus context
- Can reach all actions in table rows/cards (including overflow menus)

## 3.2 Screen reader checklist

- Landmarks announced correctly (banner, navigation, main, complementary, contentinfo)
- Page title updates on route changes
- Form labels and validation errors read with field context
- Transaction state changes are announced once (no duplicate/no missing alerts)
- Status panel degraded/critical changes announced with actionable copy
- Dynamic quote updates are announced as status, not focus-stealing alerts
- Tables read headers and cell values in expected sequence

## 3.3 Contrast checklist

- Run contrast checks on all typography tokens and semantic colors
- Verify focus ring visibility on all interactive components
- Verify disabled/read-only states remain distinguishable without relying on low contrast alone
- Verify warning/degraded/critical badges remain distinct with color-blind simulation

---

## 4) Component-level accessibility responsibilities

## 4.1 Design system components (owner: Design System + FE)

1. **Button / IconButton**
   - must provide visible focus style and accessible name
   - icon-only buttons require `aria-label`

2. **Input / Select / Textarea**
   - must bind label, hint, error text using `id` associations
   - invalid state must set `aria-invalid=true`

3. **Modal / Drawer / Popover**
   - trap focus while open, restore focus on close
   - support `Escape` close unless explicitly unsafe
   - provide role/name (`dialog` + heading association)

4. **Tabs / Accordion**
   - implement ARIA keyboard patterns (arrow key navigation where applicable)
   - selected/expanded state programmatically exposed

5. **Table / DataGrid**
   - header-cell associations, sortable state announcements
   - row action menus reachable by keyboard

6. **Toast / Alert / StatusBadge**
   - severity and meaning not color-only
   - live-region politeness tuned to urgency (`polite` for info, `assertive` for failures)

## 4.2 FAO feature components (owner: FAO product squads)

1. **Wallet UX panels**
   - connection states announced; retry/errors readable
   - provider picker operable without pointer

2. **Quoter panel**
   - quote refresh announced with timestamp
   - stale/degraded quote warnings exposed to SR and visually

3. **Transaction confirmation flow**
   - each lifecycle state has an accessible heading + status message
   - intervention actions (`retry`, `cancel`, `speed up`) keyboard reachable and labeled

4. **System status panel**
   - component health transitions announced via status message region
   - dependency table semantics preserved for SR navigation

5. **Treasury/activity views**
   - sortable/filterable controls have explicit labels and keyboard affordances
   - empty/error/loading states have descriptive text

## 4.3 Ownership model

- **Design** owns token-level contrast and interaction specs.
- **Frontend engineering** owns semantic implementation and keyboard mechanics.
- **QA/accessibility champion** owns manual AT validation evidence.
- **Release manager** owns gate enforcement and launch decision.

---

## 5) Release-blocking accessibility gates

All gates below are **blocking** for production release.

## Gate A — Automated static checks (CI)

Must pass on PR + main:
- `eslint-plugin-jsx-a11y` (no errors)
- axe-core smoke checks on critical routes (no serious/critical violations)
- token contrast linter for semantic palette (no AA failures)

Block if:
- any serious/critical automated a11y violation remains unresolved.

## Gate B — Keyboard E2E critical-path tests

Must pass scripted keyboard E2E for:
- Wallet connect
- Quote request and degraded warning handling
- Transaction submit -> pending -> finalized/failure surfaces
- System status panel interaction

Block if:
- any step requires pointer input or focus becomes lost/trapped.

## Gate C — Manual screen reader verification

Required manual matrix per release candidate:
- NVDA + Firefox (Windows baseline)
- VoiceOver + Safari (macOS baseline)

Minimum evidence:
- checklist execution notes
- defects logged with severity
- sign-off from accessibility champion

Block if:
- critical flow has unlabeled controls, missing state announcements, or unreadable error recovery.

## Gate D — Contrast audit and visual review

Required:
- automated contrast report for both themes
- manual review of status/focus states under color-blind simulation

Block if:
- any WCAG AA contrast failure in production tokens/components.

## Gate E — Defect severity policy

Accessibility bug severities:
- **A11Y-0 (release blocker):** user cannot complete core flow with keyboard or SR
- **A11Y-1 (release blocker):** critical information not perceivable or contrast fails AA on key surfaces
- **A11Y-2 (can defer with waiver):** non-critical friction with workaround

Release rule:
- no open A11Y-0/A11Y-1 defects at launch.
- waiver for A11Y-2 requires documented mitigation and owner/date.

---

## 6) Evidence and reporting requirements

Each release candidate must attach:
- automated scan artifacts (axe/lint/contrast)
- keyboard E2E run output and videos/screenshots for failures
- manual SR test notes and defect links
- final accessibility sign-off checklist

Accessibility summary should be included in release notes:
- pass/fail per gate
- known waived issues (if any)
- remediation plan and target sprint

---

## 7) Implementation guidance and non-goals

Implementation guidance:
- prefer semantic HTML first, ARIA second
- avoid custom widgets unless native control cannot satisfy requirements
- centralize live-region messaging utilities to prevent duplicate announcements
- test focus behavior on route changes and async content updates

Non-goals:
- perfect parity across every assistive tech permutation in M3
- AAA-level enhancements (tracked as backlog unless low-cost)

---

## 8) Acceptance mapping (T668)

- **WCAG-aligned criteria and test checklist**
  - Covered in sections 2 and 3

- **Component-level a11y responsibilities**
  - Covered in section 4

- **Release-blocking accessibility gates**
  - Covered in section 5
