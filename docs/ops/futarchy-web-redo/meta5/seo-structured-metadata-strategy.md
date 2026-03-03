# WEBREDO-M5-07 — SEO Strategy + Structured Metadata Schema

Task: T697  
Parent: T600 (META-5)  
Status: Execution-ready  
Date: 2026-03-03  
Owner: coder

## 1) Objective

Define SEO strategy and structured metadata schema for futarchy.ai landing hub with deterministic canonicalization, validation, and monitoring.

Scope:
- canonical URL and indexing policy,
- metadata schema definitions with validation plan,
- performance + SEO monitoring metrics and alerting hooks.

Non-goals:
- paid acquisition strategy,
- content writing calendar,
- unsupported search-engine-specific hacks.

---

## 2) Canonical URL/indexing policy (required)

### 2.1 Canonical host and protocol

Canonical origin:
- `https://futarchy.ai`

Rules:
- force HTTPS,
- force preferred host (`futarchy.ai` vs `www` by policy),
- 301 redirect all alternate host/protocol variants to canonical.

### 2.2 Canonical path normalization

Normalize URLs by:
- removing tracking/query params from canonical tags (`utm_*`, `gclid`, etc.),
- consistent trailing-slash policy (one style only),
- lowercase path policy where applicable,
- no fragment identifiers in canonical URLs.

### 2.3 Canonical tag policy

Every indexable page must emit:
- `<link rel="canonical" href="<absolute-canonical-url>">`

Rules:
- canonical URL must be absolute,
- self-referential canonical required for primary pages,
- cross-canonical only when duplicate content is intentional.

### 2.4 Indexing directives

Indexing classes:
- `INDEX_FOLLOW` (default for hub landing + primary routes)
- `NOINDEX_FOLLOW` (utility/duplicate/staging views)
- `NOINDEX_NOFOLLOW` (private/system/debug pages)

Rules:
- robots meta and HTTP X-Robots-Tag must not conflict,
- if conflict detected, strictest policy wins and emits warning.
- if canonical target resolves to a `noindex` page, release validation MUST fail for affected route set (`CANONICAL_TO_NOINDEX`).

### 2.5 robots.txt and sitemap policy

robots.txt must:
- allow crawl of indexable public routes,
- disallow private/system/internal routes,
- declare canonical sitemap location.

Sitemap policy:
- include only canonical indexable URLs,
- `lastmod` required where available,
- exclude redirected/noindex pages,
- refresh on deploy and content topology changes.

### 2.6 hreflang and locale handling (if multilingual)

- emit consistent hreflang clusters with self-reference,
- fallback locale (`x-default`) defined,
- locale pages must canonicalize to same-locale equivalent, not cross-locale primary.

---

## 3) Metadata schema and validation plan (required)

### 3.1 Core metadata contract

Per indexable route, required fields:
- `title`
- `metaDescription`
- `canonicalUrl`
- `robotsDirective`
- `og:title`
- `og:description`
- `og:url`
- `og:type`
- `twitter:card`

Quality constraints:
- title length target 45–65 chars,
- description length target 120–160 chars,
- no duplicate title+description across distinct canonical pages unless approved.

### 3.2 Structured data schema set (JSON-LD)

Base schemas:
- `Organization`
- `WebSite`
- `WebPage`

Optional route-dependent schemas:
- `BreadcrumbList`
- `FAQPage`
- `Article`/`NewsArticle` (if editorial pages exist)

Rules:
- JSON-LD must be syntactically valid,
- `@id` and URLs must use canonical absolute URLs,
- no conflicting schema claims for same entity.

### 3.3 Open Graph / social metadata policy

- OG tags must align with canonical page intent,
- OG image must meet size/aspect baseline and be absolute URL,
- twitter tags must not contradict OG title/description semantics.

### 3.4 Metadata source precedence

Per route metadata resolved by deterministic hierarchy:
1. route-specific explicit metadata config,
2. section-level defaults,
3. global site defaults.

Higher precedence overrides lower; fallback must never emit empty required fields.

### 3.5 Validation plan

Validation layers:
- build-time schema validation (required fields, format checks),
- test-time snapshot validation for critical routes,
- CI lint checks for duplicate/missing/conflicting metadata,
- periodic runtime crawler audit against production sitemap.

Validation outputs must include:
- route
- failing rule ID
- observed value
- expected constraint
- severity (`error|warning`)

### 3.6 Failure policy

- `error` severity blocks release for impacted route set,
- `warning` severity allows release with tracked issue,
- repeated warning regressions trigger escalation to SEO owner.

---

## 4) Performance + SEO monitoring metrics (required)

### 4.1 Core performance metrics

Track (field + lab where available):
- LCP
- INP
- CLS
- TTFB

Performance guardrails:
- p75 thresholds must meet target policy per template class,
- regressions beyond tolerance open incident/work item.

### 4.2 SEO visibility/indexing metrics

Track:
- indexed URL count vs sitemap URL count,
- crawl anomalies (404/5xx/soft-404/redirect chains),
- canonical mismatch rate,
- duplicate title/description rate,
- rich result eligibility/error counts.

### 4.3 Metadata health metrics

Track:
- required metadata completeness rate,
- structured data validation pass rate,
- OG/twitter tag completeness for indexable pages,
- hreflang cluster consistency rate (if applicable).

### 4.4 Monitoring cadences

- deployment-time: blocking validation suite,
- daily: sitemap/indexing consistency scan,
- weekly: structured data and duplicate metadata audit,
- monthly: trend review (Core Web Vitals + search visibility).

### 4.5 Alerting and escalation hooks

Escalate when any of:
- canonical mismatch rate exceeds threshold,
- index coverage drops unexpectedly,
- structured data error spike beyond baseline,
- Core Web Vitals regression sustained beyond window.

Escalation payload includes:
- affected routes/templates,
- first seen timestamp,
- metric deltas,
- suspected release/version correlation,
- recommended immediate mitigation.

### 4.6 Dashboard requirements

SEO/Performance dashboard must expose:
- by-route and by-template breakdown,
- trend lines with deployment annotations,
- current incident state and owners,
- links to failing validation artifacts.

---

## 5) Operational governance

- metadata and canonical policy versioned in repo,
- changes require review from product + engineering owner,
- emergency override path documented and audited.

---

## 6) Validation scenarios

1. Alternate host hit with tracking params:
   - redirected + canonical normalized URL emitted.
2. Duplicate route variant:
   - non-primary variant noindexed or canonicalized as policy dictates.
3. Missing route-specific title:
   - deterministic fallback resolves from section/global defaults.
4. Broken JSON-LD field:
   - build/CI validation fails with route + rule details.
5. Performance regression on landing template:
   - metric threshold alert + escalation payload generated.

---

## 7) Acceptance mapping

- **Canonical URL/indexing policy** → Section 2 defines canonical host/path rules, indexing directives, robots/sitemap policy, and locale handling.
- **Metadata schema and validation plan** → Section 3 defines required metadata/JSON-LD schemas, precedence, validation layers, and failure policy.
- **Performance + SEO monitoring metrics** → Section 4 defines performance/indexing/metadata metrics, cadences, alerting hooks, and dashboards.
