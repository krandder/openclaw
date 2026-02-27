# T696 — Trust Layer Spec (Audits / Docs / Code / Risk Disclosures)

Date: 2026-02-27 UTC  
Task: T696  
Parent: T600 (META-5)

## Objective

Specify the landing-hub trust layer modules on `futarchy.ai` that expose verifiable trust artifacts (audits, documentation, code, risk disclosures), including rules for stale/missing artifacts and legal/risk placement.

---

## 1) Trust layer purpose and placement

Trust layer goals:
1. reduce user uncertainty before routing into Townhall, FAO, or Markets,
2. provide fast access to verifiable artifacts,
3. prevent trust theater by showing freshness/coverage state explicitly.

Recommended placement:
- below hero + primary route cards,
- above deep-link content,
- visible without excessive scrolling on common desktop breakpoints.

---

## 2) Trust artifact categories and display rules

## 2.1 Canonical trust categories

Trust layer must include four primary categories:

1. **Audits**
- security audits, review reports, assurance summaries
- include auditor name, date, scope tag, and report link

2. **Docs**
- protocol docs, governance docs, integration docs, changelog references
- include last updated date and section/type label

3. **Code**
- canonical repository links, release tags, commit transparency links
- include source host, default branch/release tag, and license indicator

4. **Risk disclosures**
- market risk, smart-contract risk, governance/process risk, operational risk
- include concise summary + “read full disclosure” link

## 2.2 Display rules

For each category card/module, display:
- title + one-line explanatory subtitle,
- freshness state badge (`fresh`, `stale`, `missing`, `partial`),
- last verified timestamp,
- primary CTA (`View audit`, `Read docs`, `View code`, `Read risks`).

Ordering priority:
1. Audits
2. Risk disclosures
3. Docs
4. Code

Rationale: safety context should precede implementation detail for first-time users.

## 2.3 Badge semantics

- `fresh`: artifact updated/verified within defined freshness window
- `stale`: artifact exists but outside freshness window
- `partial`: category present but incomplete coverage
- `missing`: required artifact absent

Freshness windows (proposal defaults):
- audits: 180 days
- docs key pages: 30 days
- risk disclosures: 30 days or next release, whichever first
- code release metadata: 14 days

---

## 3) Stale/missing artifact handling

## 3.1 Handling policy

If artifact state is `stale`:
- show stale badge with explicit age (e.g., “Stale: 243 days old”),
- keep link available,
- show soft warning text and planned refresh note if known.

If artifact state is `missing`:
- show missing badge,
- remove broken/placeholder outbound link,
- show explicit fallback text (“Artifact not yet published”),
- require issue/ticket reference for publication plan.

If artifact state is `partial`:
- show scope caveat (“Covers core contracts only”),
- link coverage details,
- avoid broad claims like “fully audited.”

## 3.2 Routing impact rules

- `missing` risk disclosures for a destination => destination card must include warning state.
- critical missing audit for active market contracts => show elevated caution banner on landing trust strip.
- trust state must never silently fail; unknown state resolves to at least `partial` with warning copy.

## 3.3 Monitoring + alerting

Track:
- stale artifact count by category
- missing artifact count by category
- trust-card click-through by state (`fresh/stale/missing/partial`)
- warning impression rate

Alert thresholds:
- any required category enters `missing` in production => warning alert
- >=2 required categories stale > 2x freshness window => high alert

---

## 4) Legal/risk disclosure placement policy

## 4.1 Placement hierarchy

Risk/legal content must appear at three levels:

1. **Inline concise disclosure (landing trust layer)**
- one to two lines near trust modules and conversion controls
- purpose: immediate awareness without blocking exploration

2. **Destination-aware notice (route cards / pre-handoff)**
- show route-specific risk note before leaving landing when material
- especially for Markets and high-volatility surfaces

3. **Full disclosure page(s)**
- detailed policy text accessible via explicit “Read full risk disclosure” links

## 4.2 Wording constraints

- must avoid guarantees, certainty claims, or implied financial advice
- must use plain-language risk framing (loss, volatility, smart-contract risk, governance risk)
- must avoid burying material risk in non-prominent footer-only placements

## 4.3 Display constraints by viewport

Desktop:
- concise disclosure visible in trust section without extra click

Mobile:
- concise disclosure visible within first trust viewport block
- full disclosure link must remain reachable without hunting in deep footer menus

## 4.4 Compliance and change control

- legal/risk copy changes require legal/compliance reviewer sign-off where applicable
- update log must capture copy change date, owner, and linked ticket/PR

---

## 5) Data model and governance

Required trust artifact fields:
- `category` (`audit|docs|code|risk`)
- `title`
- `url`
- `lastVerifiedAt`
- `freshnessWindowDays`
- `state` (`fresh|stale|partial|missing`)
- `coverageNote` (optional)
- `owner`
- `source` (manual/system)

Governance:
- designated owner per category
- weekly trust artifact review cadence
- incident pathway for incorrect/misleading trust states

---

## 6) QA checklist

1. verify all four trust categories render with state badges
2. verify stale/missing/partial handling copy and links
3. verify no broken links when artifact state is missing
4. verify risk disclosure appears inline and links to full text
5. verify destination warning propagation on critical missing states
6. verify artifact metadata fields and freshness calculations

---

## 7) Acceptance mapping (T696)

- **Trust artifact categories and display rules**
  - Covered in section 2

- **Stale/missing artifact handling**
  - Covered in section 3

- **Legal/risk disclosure placement policy**
  - Covered in section 4
