# T669 — FAO i18n + Number/Currency Formatting Strategy

Date: 2026-02-26 UTC  
Parent: T598 (META-3)

## Objective
Define internationalization (i18n) and locale-aware number/currency formatting strategy for FAO portal surfaces with predictable fallback behavior, consistent financial precision rules, and governed translation lifecycle.

Primary surface:
- `fao.futarchy.ai`

Related surfaces:
- `townhall.futarchy.ai`
- `markets.futarchy.ai`

---

## 1) Locale model

## 1.1 Supported locale identifiers

Locale IDs must use BCP-47 tags (examples):
- `en-US` (default)
- `en-GB`
- `es-ES`
- `pt-BR`
- `tr-TR`
- `zh-CN`

Locale model fields:
- `locale` (UI language + formatting defaults)
- `numberingSystem` (optional override)
- `timeZone` (independent from language)
- `currencyDisplayPreference` (`symbol|code|name`)

## 1.2 Resolution priority

Locale is resolved in this order:
1. explicit user preference
2. organization/team preference (if user unset)
3. browser/device `Accept-Language`
4. platform default (`en-US`)

## 1.3 Runtime fallback behavior

Fallback chain:
1. exact locale match (e.g., `pt-BR`)
2. language-level match (e.g., `pt`)
3. default locale (`en-US`)

If translation key missing after fallback:
- render default-locale string
- log missing-key telemetry event
- never render raw key in production UI unless all tiers fail

If all tiers fail:
- render `[[i18n_unavailable:<key>]]` and emit high-priority localization error event

---

## 2) Message formatting and interpolation rules

1. All user-visible copy must use translation keys (no hardcoded UI literals).
2. ICU-style placeholders required for dynamic values.
3. Pluralization must use locale-aware ICU plural rules.
4. Gender/case-sensitive grammar features must use locale-specific message variants where required.
5. Dates/times must be formatted with locale + user/org timezone.

Interpolation safety:
- escape untrusted values by default
- no HTML injection in translated copy without explicit safe rendering path

---

## 3) Currency formatting strategy

## 3.1 Currency source of truth

Each monetary value must carry:
- `amount` (decimal string/integer minor units at API boundary)
- `currency` (ISO-4217)
- `precisionClass` (`fiat|token|ratio|bps`)

Currency symbol and fraction digits derive from ISO-4217 + override table for product needs.

## 3.2 Display modes

Supported display modes:
- **Standard**: localized full value with separators (e.g., `$1,234.56`)
- **Compact**: abbreviated notation for large values (e.g., `$1.23M`)
- **Code-first**: `USD 1,234.56` for ambiguous symbol contexts

Default mode by context:
- detail views: Standard
- table/list high-density cells: Compact (with tooltip/full value)
- exports/audit logs: Code-first standard (non-compact)

## 3.3 Precision and rounding rules

Fiat currencies:
- default fraction digits per ISO-4217 (e.g., USD=2, JPY=0)
- internal computations keep high precision; UI rounds for display only

Token/crypto amounts:
- display precision by asset policy (typically 2–8 decimals)
- trim trailing zeros in compact contexts

Ratios/percentages:
- default 2 decimals (e.g., `12.34%`)
- risk-critical metrics may require 4 decimals per metric spec

Basis points (bps):
- integer display by default (`125 bps`)
- decimal bps only when explicitly configured

Rounding policy:
- default `half-even` for financial summaries
- if legal/compliance copy requires, allow per-metric `half-up` override with explicit annotation

## 3.4 Negative and signed values

- negatives use locale-appropriate minus sign formatting
- accounting mode optional for finance reports: parentheses for negatives
- signed deltas must include explicit sign (`+`/`−`) in change contexts

---

## 4) Compact notation rules

Compact notation thresholds (default):
- >= 1,000 -> `K`
- >= 1,000,000 -> `M`
- >= 1,000,000,000 -> `B`
- >= 1,000,000,000,000 -> `T`

Locale-aware compact behavior:
- use Intl compact notation where stable and linguistically correct
- fallback to product-defined abbreviations if locale compact patterns unavailable

Precision in compact mode:
- 1–2 significant decimals by magnitude
- always provide full value in tooltip/details panel

Risk/compliance override:
- values used in legal-risk disclosures must avoid compact mode unless explicitly permitted by policy

---

## 5) Number formatting strategy (non-currency)

Metric categories:
- counts (`1,234`)
- percentages (`12.3%`)
- ratios (`1.25x`)
- durations (`2h 15m` localized)
- block/sequence identifiers (non-localized raw)

Rules:
1. user-facing numeric metrics use locale thousands/decimal separators
2. technical identifiers (hashes, ids, addresses) are not localized
3. machine-export and CSV formats use stable non-localized numeric serialization

---

## 6) Locale fallback + error handling

## 6.1 Missing translations

On missing key:
1. fallback chain resolution
2. emit telemetry `I18N_MISSING_KEY`
3. aggregate missing-key dashboard by release

## 6.2 Formatting failure

If formatter throws or locale unsupported:
1. fallback to default locale formatter
2. attach warning indicator in telemetry (`I18N_FORMAT_FALLBACK`)
3. never block page render

## 6.3 Unsupported currency code

If currency unknown:
- display code-first raw (`<CODE> <amount>`)
- emit `I18N_UNKNOWN_CURRENCY` event
- mark value provenance as degraded for operator diagnostics

---

## 7) Translation governance

## 7.1 Ownership and workflow

Roles:
- Product owner: semantic intent approval
- Localization owner: language quality and glossary consistency
- Engineering owner: key lifecycle, extraction, runtime integrity

Workflow:
1. key added in source locale (`en-US`)
2. PR check validates key naming/schema
3. translation batch created with context notes/screenshots
4. localization QA signoff
5. release with missing-key budget gate

## 7.2 Quality gates

Release gates:
- critical workflow keys: 100% translated in target release locales
- non-critical keys: >=98% translated allowed with fallback
- no unresolved ICU syntax errors

## 7.3 Change management

- key deletions require deprecation window (>=1 release cycle)
- renamed keys require migration map to avoid runtime misses
- translation memory and glossary updates tracked per sprint/release

---

## 8) Key naming conventions

Key format:
`<surface>.<module>.<component>.<semanticName>[.<variant>]`

Examples:
- `fao.treasury.panel.totalValue.label`
- `fao.treasury.panel.totalValue.tooltip`
- `fao.risk.banner.critical.headline`
- `fao.activity.feed.emptyState.message`

Rules:
1. semantic names, not presentation names (`headline`, not `redText`)
2. stable keys across copy tweaks (avoid churn)
3. no dynamic key generation at runtime
4. reserve suffixes:
   - `.label`
   - `.description`
   - `.headline`
   - `.cta`
   - `.error`
   - `.tooltip`

Namespace boundaries:
- `fao.*` for FAO portal strings
- `townhall.*` and `markets.*` maintain separate namespaces
- shared cross-surface strings under `shared.*` with strict review

---

## 9) Testing and observability requirements

Required tests:
1. locale resolution tests (preference chain)
2. fallback behavior tests for missing keys
3. currency precision tests by ISO code and asset class
4. compact notation snapshot tests across top locales
5. ICU plural/interpolation tests for dynamic copy
6. key naming lint checks in CI

Observability:
- missing key rate
- fallback formatter rate
- per-locale render errors
- untranslated key count by release

Alert thresholds:
- critical route missing-key rate >0.1% => release warning
- formatter fallback spikes >0.5% of requests => incident review

---

## 10) Acceptance mapping (T669)

- **Locale model + fallback behavior**
  - Covered in sections 1 and 6

- **Currency/precision and compact notation rules**
  - Covered in sections 3 and 4

- **Translation governance and key naming conventions**
  - Covered in sections 7 and 8
