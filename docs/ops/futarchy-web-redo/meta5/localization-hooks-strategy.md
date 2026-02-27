# T699 — Localization Hooks Strategy (Landing Hub)

Date: 2026-02-27 UTC  
Task: T699  
Parent: T600 (META-5)

## Objective

Define localization hooks and content architecture for future language expansion on the `futarchy.ai` landing hub, with predictable fallback behavior, robust formatting primitives, and governed copy-update workflow.

---

## 1) Scope and principles

In scope:
- landing hub copy and UI labels,
- routing card text (Townhall / FAO / Markets),
- trust/risk disclosure short-form copy,
- shared formatting hooks used by landing modules.

Principles:
1. locale-safe by default (no hardcoded user-visible strings),
2. deterministic fallback path for missing translations,
3. centralized formatting for plural/number/date/currency semantics,
4. governed change process to keep copy consistent across locales.

---

## 2) Translation key strategy and fallback locale behavior

## 2.1 Key naming strategy

Use hierarchical, stable keys by surface + module + semantic intent:

Pattern:
- `landing.<section>.<component>.<token>`

Examples:
- `landing.hero.title`
- `landing.hero.subtitle`
- `landing.routes.townhall.cta`
- `landing.routes.fao.best_for`
- `landing.trust.risk_disclosure.inline`
- `landing.status.degraded.banner`

Rules:
- keys must be semantic, not English-string-derived,
- key renames require migration mapping,
- deprecated keys must include sunset date and replacement key.

## 2.2 Locale bundles

Required bundle structure:
- `en` as default source locale,
- regional variants optional (`en-US`, `en-GB`, etc.),
- future locales (`es`, `pt-BR`, etc.) inherit via fallback chain.

Bundle metadata must include:
- locale code,
- version,
- source revision,
- completion percentage.

## 2.3 Fallback behavior

Fallback resolution order:
1. exact locale (e.g., `pt-BR`)
2. language base (e.g., `pt`)
3. default locale (`en`)
4. final hard fail marker (developer-visible only, never raw key in prod UX)

User-facing fallback policy:
- if key missing in requested locale, show default-locale copy,
- log `i18n_missing_key` telemetry with locale/key/context,
- avoid mixed-language blocks for high-visibility composite components when possible (prefer section-level fallback consistency).

Release guard:
- if critical CTA keys are missing in a launch locale, locale must not be enabled publicly.

---

## 3) Plural/number/date formatting hooks

## 3.1 Pluralization hooks

Use ICU-style message patterns (or equivalent) for count-based strings.

Example categories:
- one vs other,
- zero-state explicit copy where needed,
- locale-specific plural forms supported by formatter engine.

Rule:
- no manual string concatenation for count phrases.

## 3.2 Number formatting hooks

All numbers must pass through locale-aware formatter wrappers:
- percentages,
- compact numbers (`1.2K`, locale-appropriate),
- decimals and group separators,
- optional sign display.

Rule:
- do not pre-format numeric literals in translation strings when dynamic values are expected.

## 3.3 Date/time formatting hooks

Date/time display requirements:
- locale-aware date order and month names,
- explicit timezone policy for landing status timestamps (default UTC unless user preference available),
- relative-time hook for freshness badges (`updated 2h ago`) with locale-aware grammar.

## 3.4 Currency and risk-value formatting

Where monetary values are shown in landing surfaces:
- use currency code-aware formatter,
- support narrow and standard symbol styles,
- preserve precision policy by context,
- never inject currency via plain string templates.

---

## 4) Content architecture for future language expansion

## 4.1 Copy segmentation

Partition copy into translation domains:
1. `landing-core` (hero, routing cards, lifecycle copy)
2. `landing-trust` (audits/docs/code/risk labels)
3. `landing-status` (degradation/maintenance messages)
4. `landing-legal` (short-form legal/risk disclosures)

Benefits:
- scoped translation workflows,
- safer partial rollouts,
- easier QA ownership by domain.

## 4.2 Locale rollout stages

Proposed rollout levels:
- **L0**: default locale only (`en`)
- **L1**: experimental locale behind feature flag
- **L2**: public beta locale with fallback monitoring
- **L3**: GA locale with KPI/SLA tracking

Promotion requirements:
- minimum completion threshold met,
- critical-path key coverage complete,
- linguistic QA and functional QA passed.

## 4.3 Non-translatable tokens

Mark non-localizable tokens explicitly:
- product names (`Townhall`, `FAO`, `Markets`) unless official localized names exist,
- technical codes/IDs,
- brand/legal entities.

---

## 5) Governance workflow for copy updates

## 5.1 Roles

- Product/content owner: source copy intent and acceptance
- Localization owner: translation quality and locale readiness
- Engineering owner: key integrity and runtime fallback behavior
- Legal/compliance reviewer: risk/legal copy approvals where required

## 5.2 Update workflow

1. Source copy proposal created with key diff and rationale.
2. Product/content review approves semantics.
3. Localization updates target locale bundles.
4. Engineering runs key coverage + fallback checks.
5. QA validates visual fit and formatting behavior per locale.
6. Release decision based on locale rollout stage gates.

## 5.3 Required checks per copy change

- key existence lint for all active locales,
- no orphan/dead keys introduced,
- no formatting-token mismatch (e.g., placeholder drift),
- screenshot/diff QA for desktop + mobile for changed modules.

## 5.4 Change log and versioning

Each localization release must record:
- changed keys,
- impacted locales,
- reviewer approvals,
- rollout level change (if any),
- known fallback exceptions and planned resolution date.

---

## 6) Monitoring and quality signals

Track:
- missing-key rate by locale,
- fallback-hit rate by locale and section,
- formatting error rate (`plural/number/date`),
- locale-specific conversion deltas on landing CTA funnels,
- untranslated-string detection incidents.

Alert triggers:
- critical CTA key missing in active locale,
- fallback-hit rate > 2% for active locale over 24h,
- formatting errors on critical banners/CTAs.

---

## 7) QA checklist

1. verify key naming follows strategy and no hardcoded strings in localized modules
2. verify fallback chain behavior with forced missing-key scenarios
3. verify plural/number/date/currency hooks across at least two locales
4. verify governance update workflow artifacts attached in PR
5. verify locale rollout gate criteria before enabling non-default locale

---

## 8) Acceptance mapping (T699)

- **Translation key strategy and fallback locale behavior**
  - Covered in section 2

- **Plural/number/date formatting hooks**
  - Covered in section 3

- **Governance workflow for copy updates**
  - Covered in section 5
