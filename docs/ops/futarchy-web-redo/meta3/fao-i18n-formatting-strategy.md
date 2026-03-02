# T669 — FAO i18n + Number/Currency Formatting Strategy

Date: 2026-03-02 UTC  
Parent: T598 (META-3)

## Objective
Define a production-safe internationalization strategy for FAO surfaces that guarantees:
- deterministic locale resolution + fallback behavior
- consistent locale-aware number/currency formatting
- governed translation lifecycle with stable key conventions

Primary surface:
- `fao.futarchy.ai`

Related surfaces:
- `townhall.futarchy.ai`
- `markets.futarchy.ai`

---

## 1) Locale model and fallback behavior

### 1.1 Locale object model

All requests/UI sessions resolve a `LocaleContext` with:
- `languageTag` (BCP-47, e.g. `en-US`, `pt-BR`)
- `baseLanguage` (derived, e.g. `en`, `pt`)
- `numberingSystem` (optional explicit override)
- `timeZone` (IANA, independent of language)
- `currencyDisplayPreference` (`symbol | code | name`)

### 1.2 Supported locale tiers

- **Tier A (fully QA’d):** `en-US` (default), `pt-BR`, `es-ES`
- **Tier B (best-effort):** `en-GB`, `tr-TR`, `zh-CN`
- New locales start as Tier B and move to Tier A only after translation + formatting + QA gates pass.

### 1.3 Locale resolution priority

Resolve locale in this deterministic order:
1. explicit user profile preference
2. organization/team preference (if user unset)
3. `Accept-Language` (first supported match)
4. product default: `en-US`

### 1.4 String fallback chain

For every key lookup:
1. exact locale (`pt-BR`)
2. base language (`pt`)
3. default locale (`en-US`)

If unresolved after all tiers:
- render `[[i18n_unavailable:<key>]]` (only terminal fallback)
- emit telemetry: `I18N_MISSING_KEY_HARD`

If resolved through fallback (not exact):
- render resolved value
- emit telemetry: `I18N_MISSING_KEY_SOFT`

**Rule:** never show raw key names to end users in production.

### 1.5 Formatter fallback behavior

If `Intl` formatting fails for locale/currency:
1. retry with default locale `en-US`
2. preserve value semantics (no value mutation)
3. emit `I18N_FORMAT_FALLBACK`
4. do not block render path

---

## 2) Message formatting and interpolation rules

1. All user-visible copy must come from translation keys (no hardcoded literals in components).
2. Use ICU message format for placeholders/plurals/select.
3. Plural logic must be locale-native (ICU plural categories).
4. Date/time strings must use locale + resolved user/org timezone.
5. Untrusted interpolated values are escaped by default.
6. Rich text in translations is opt-in and component-whitelisted only.

---

## 3) Currency formatting strategy

### 3.1 Monetary value contract

Each monetary payload must include:
- `amount`: decimal string (or minor-units integer at API boundary)
- `currency`: ISO-4217 code when fiat (`USD`, `EUR`, `JPY`)
- `precisionClass`: `fiat | token | ratio | bps`

### 3.2 Display modes

- **Standard:** localized separators, full precision policy (`$1,234.56`)
- **Compact:** abbreviated for dense UI (`$1.23M`) + full value in tooltip/details
- **Code-first:** `USD 1,234.56` (exports/audit/ambiguous symbol contexts)

Default by context:
- detail panels/forms: Standard
- dense tables/cards: Compact
- audit logs/exports/legal docs: Code-first (non-compact)

### 3.3 Precision rules

**Fiat:**
- default fraction digits from ISO-4217
- UI rounds for display only; computation precision remains higher upstream

**Tokens/crypto-like assets:**
- policy-defined display precision per asset (usually 2–8 decimals)
- trim trailing zeros for readability unless fixed decimals are mandated by surface

**Percentages/ratios:**
- percentages default `2` decimals (`12.34%`)
- risk-critical metrics may opt into `4` decimals by metric-level config
- multiplicative ratios default to `2` decimals + suffix `x` (`1.25x`)

**Basis points (bps):**
- integer by default (`125 bps`)
- decimal bps only when explicitly configured

### 3.4 Rounding and sign behavior

- default rounding mode: **half-even** (banker’s rounding)
- optional per-metric override: **half-up** (must be explicitly documented)
- deltas must render explicit sign (`+`/`−`)
- accounting views may use negative parentheses via explicit mode flag

### 3.5 Unknown currency handling

If currency code unsupported/unknown:
- render code-first raw (`<CODE> <amount>`)
- emit `I18N_UNKNOWN_CURRENCY`
- do not infer or auto-map to nearest symbol

---

## 4) Compact notation rules

### 4.1 Thresholds

Default compact thresholds:
- `>= 1,000` → thousand
- `>= 1,000,000` → million
- `>= 1,000,000,000` → billion
- `>= 1,000,000,000,000` → trillion

### 4.2 Locale-aware rendering

- prefer `Intl.NumberFormat(..., { notation: 'compact' })`
- locale-specific forms are authoritative where available (not hardcoded English suffixes)
- fallback to product abbreviation map only if locale compact data unavailable

### 4.3 Compact precision

- target 1–2 decimals in compact mode
- avoid false precision (e.g., don’t show `1.23456M`)
- always expose full non-compact value in tooltip/expanded row/details drawer

### 4.4 Compliance override

Risk/legal/compliance surfaces default to **non-compact** unless policy explicitly permits compact notation.

---

## 5) Number formatting rules (non-currency)

Metric classes:
- counts (`12,345` localized)
- percentages (`12.3%`)
- ratios (`1.25x`)
- durations (`2h 15m`, localized unit labels)
- identifiers/hashes/addresses (non-localized exact strings)

Rules:
1. Human-readable metrics use locale decimal/group separators.
2. IDs, hashes, addresses, and version strings are never locale-mutated.
3. CSV/API exports use stable machine serialization (locale-independent).

---

## 6) Translation governance

### 6.1 Ownership model

- **Product owner:** semantic meaning and UX intent approval
- **Localization owner:** linguistic quality + glossary consistency
- **Engineering owner:** key lifecycle, extraction pipeline, runtime guarantees

### 6.2 Workflow

1. Add key in source locale (`en-US`) with developer context note.
2. CI validates key format, duplicates, and ICU syntax.
3. Translation batch generated with screenshots/context.
4. Localization QA reviews target locales.
5. Release gate validates completion thresholds before ship.

### 6.3 Release quality gates

- Critical-path keys: `100%` translated in release locales
- Non-critical keys: `>= 98%` translated allowed with soft fallback
- ICU syntax errors: `0` tolerated
- Missing-key hard fallbacks on critical routes: `0` tolerated

### 6.4 Change management

- key deletion requires deprecation period (minimum 1 release)
- key rename requires alias/migration map
- glossary updates are versioned and tied to release notes

---

## 7) Key naming conventions

### 7.1 Naming pattern

`<surface>.<module>.<component>.<semanticName>[.<variant>]`

Examples:
- `fao.treasury.panel.totalValue.label`
- `fao.treasury.panel.totalValue.tooltip`
- `fao.risk.banner.warning.headline`
- `fao.activity.feed.emptyState.message`

### 7.2 Rules

1. Use semantic names, not visual styles (`headline`, not `redText`).
2. Keep keys stable across copy edits (avoid churn).
3. No runtime dynamic key concatenation.
4. Reserve common suffixes:
   - `.label`
   - `.description`
   - `.headline`
   - `.cta`
   - `.error`
   - `.tooltip`
   - `.helperText`

### 7.3 Namespace boundaries

- `fao.*` for FAO-only strings
- `townhall.*` and `markets.*` remain isolated
- cross-surface shared copy in `shared.*` with stricter review

---

## 8) Testing and observability requirements

Required test coverage:
1. locale resolution precedence tests
2. translation fallback chain tests
3. currency precision/rounding tests by code and `precisionClass`
4. compact notation snapshots in top locales
5. ICU plural/interpolation validation tests
6. lint rule for key naming + banned hardcoded literals

Required telemetry:
- `I18N_MISSING_KEY_SOFT`
- `I18N_MISSING_KEY_HARD`
- `I18N_FORMAT_FALLBACK`
- `I18N_UNKNOWN_CURRENCY`

Alerting thresholds:
- critical-route hard missing-key rate `> 0.1%` → release warning
- formatter fallback rate `> 0.5%` requests → incident review

---

## 9) Acceptance mapping (T669)

- **Locale model + fallback behavior** → Sections 1, 2, 8
- **Currency/precision + compact notation rules** → Sections 3, 4, 5
- **Translation governance + key naming conventions** → Sections 6, 7
