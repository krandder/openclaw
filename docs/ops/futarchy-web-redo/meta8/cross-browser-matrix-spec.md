# T724 — Cross-Browser Matrix + Compatibility Policy

Date: 2026-02-28 UTC  
Task: T724  
Parent: T603 (META-8)

## Objective

Define the cross-browser test matrix and compatibility policy for Futarchy web surfaces, including supported browser/version/device combinations, must-pass critical paths, and governance for known exceptions.

---

## 1) Scope and compatibility principles

In scope surfaces:
- landing hub (`futarchy.ai`)
- Townhall
- FAO
- Markets
- shared auth/session and wallet-connect flows

Principles:
1. prioritize real user coverage and risk-critical flows,
2. define explicit support tiers (not implicit best effort),
3. block release when must-pass critical paths fail on supported tiers,
4. track exceptions transparently with owner, expiry, and mitigation.

---

## 2) Browser/version/device matrix

## 2.1 Support tiers

- **Tier 1 (fully supported)**
  - release-blocking for critical-path failures.

- **Tier 2 (supported with caveats)**
  - critical failures require explicit exception record before release.

- **Tier 3 (best effort)**
  - no release block by default; issues tracked and prioritized by impact.

## 2.2 Matrix definition

| Browser | Version policy | Desktop OS | Mobile OS | Tier |
|---|---|---|---|---|
| Chrome | latest stable + previous major | macOS / Windows / Linux | Android Chrome | Tier 1 |
| Safari | latest stable + previous major | macOS Safari | iOS Safari (current + previous iOS major) | Tier 1 |
| Firefox | latest stable + previous major | macOS / Windows / Linux | Android Firefox (latest stable) | Tier 1 (desktop), Tier 2 (mobile) |
| Edge (Chromium) | latest stable + previous major | Windows / macOS | n/a | Tier 2 |
| WebView in-app browsers | current major only where measurable | n/a | iOS/Android webviews | Tier 3 |

## 2.3 Device class coverage

Required device classes:
- desktop: standard viewport + high-DPI variant
- mobile: small (<=390px), medium (~430px), large (~480px)
- tablet: one representative iPad/Android profile for responsive sanity checks

Minimum execution set per release:
- one real or high-fidelity environment per Tier 1 browser/device class
- automation + manual verification blend for wallet and signing UX

---

## 3) Must-pass critical paths

## 3.1 Global must-pass paths

1. Landing load and route selection to Townhall/FAO/Markets
2. Authentication/session continuity across navigation
3. Wallet connect/disconnect and permission prompts
4. Core read path rendering (list/detail/status components)
5. Core write path initiation (proposal create entry, trade entry, action confirmation)

## 3.2 Domain-specific critical paths

Townhall:
- proposal list -> detail -> create/edit entry flow

FAO:
- treasury dashboard load -> key interaction panels render and update

Markets:
- market list -> detail -> trade preflight and submit entry path

Cross-cutting:
- stale/degraded warning banners render and do not block allowed safe actions
- legal/risk disclosure trigger points are reachable and visible

## 3.3 Pass/fail policy

Tier 1:
- any critical path failure is release-blocking.

Tier 2:
- critical path failures require approved known-exception record and mitigation.

Tier 3:
- failures logged with severity and backlog owner; block only if broad user impact or security/compliance implications.

---

## 4) Test execution policy

## 4.1 Cadence

- PR checks: smoke tests on representative Chromium + WebKit baseline
- nightly: expanded matrix across Tier 1 combinations
- pre-release: full critical-path run for Tier 1 + targeted Tier 2
- post-release: monitoring + rapid confirmation on top user-agent mix

## 4.2 Automation vs manual split

Automate:
- navigation, rendering assertions, baseline interaction flows,
- non-wallet deterministic UI paths,
- regression snapshots for layout/interaction sanity.

Manual/assisted:
- wallet signing prompts and browser-specific permission dialogs,
- Safari/iOS interaction quirks,
- accessibility and gesture-sensitive mobile interactions.

---

## 5) Known exception governance process

## 5.1 Exception record requirements

Each known exception must include:
- exception ID
- browser/version/device affected
- impacted path(s)
- severity and user impact estimate
- workaround/mitigation
- owner
- target fix milestone
- expiry date

## 5.2 Approval workflow

- submitter: QA/domain owner
- required approvers: product owner + engineering owner
- security/compliance reviewer required if issue impacts write-path safety, disclosures, or jurisdiction controls

Rules:
- no open-ended exceptions (expiry mandatory)
- expired exceptions become release blockers unless renewed with justification
- repeated renewals trigger escalation review

## 5.3 User-facing mitigation policy

When exception affects user-critical behavior:
- provide in-product fallback guidance where possible,
- avoid silent failure patterns,
- include support/help route for blocked users.

---

## 6) Reporting and observability

Track:
- pass rate by browser/version/device tier
- critical-path failure count by release
- exception count + age + renewal rate
- real-user error signals by user-agent family
- browser-specific conversion drop deltas

Alerting suggestions:
- sudden spike in browser-specific errors on Tier 1
- any post-release critical-path break on Tier 1
- exception backlog growth beyond governance thresholds

---

## 7) QA checklist

1. verify matrix includes required browser/version/device combinations
2. verify must-pass critical paths executed on Tier 1 combinations
3. verify Tier-based pass/fail gating is applied correctly
4. verify known exceptions have full metadata + approvals + expiry
5. verify mitigations and user guidance exist for high-impact exceptions
6. verify reporting includes pass rates and exception aging

---

## 8) Acceptance mapping (T724)

- **Browser/version/device matrix**
  - Covered in section 2

- **Must-pass critical paths**
  - Covered in section 3

- **Known exception governance process**
  - Covered in section 5
