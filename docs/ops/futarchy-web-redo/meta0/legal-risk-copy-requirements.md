# T613 — Legal/Risk Copy & Disclaimer Requirements (No Final Legal Text)

Date: 2026-03-01 UTC  
Parent: T595 (META-0)  
Source plan: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## 1) Objective and scope

Define **where legal/risk messaging must appear**, **which warning class is required**, and **when acknowledgements are mandatory** across:
- `futarchy.ai`
- `townhall.futarchy.ai`
- `fao.futarchy.ai`
- `markets.futarchy.ai`

This spec defines requirements only. It does **not** provide final legal prose.
Final wording is counsel-owned.

---

## 2) Disclaimer taxonomy (requirement classes)

Every placement below maps to one or more classes:

- **L1 — Informational / no advice**
  - Content is informational and not investment/legal/tax advice.
- **L2 — Risk of loss / volatility**
  - Participation may cause partial or total loss; outcomes are volatile.
- **L3 — Non-custodial responsibility**
  - User is responsible for wallet custody, chain/network, and signature actions.
- **L4 — Eligibility / jurisdiction**
  - Access/use may be restricted by jurisdiction, sanctions, age, or local law.
- **L5 — Data dependency / freshness limits**
  - Displayed values/status may lag due to indexing/oracle/provider dependencies.
- **L6 — Governance/outcome uncertainty**
  - Proposal/market outcomes and timelines are uncertain and may change.
- **L7 — Fees/slippage/execution conditions**
  - Final execution can differ due to fees, liquidity, slippage, and network conditions.
- **L8 — Third-party links/services**
  - External services are governed by separate terms/privacy and outside direct control.
- **L9 — Availability / maintenance limitations**
  - No uninterrupted availability guarantee; maintenance/degradation can occur.

---

## 3) Required disclaimer contexts mapped to user flows

## 3.1 Global contexts (all subdomains)

- **GC-01: Global footer legal access**
  - Required classes: L1, L2, L4, L8, L9
  - Trigger: every page render
  - Requirement: always-visible legal link + short-form risk pointer.

- **GC-02: First high-risk action gate (per session)**
  - Required classes: L2, L3, L4
  - Trigger: first trade/proposal-publish/treasury-write attempt
  - Requirement: acknowledgment checkpoint with versioned policy id + timestamp.

- **GC-03: Pre-signature confirmation context**
  - Required classes: L2, L3, L7
  - Trigger: before final wallet signature
  - Requirement: concise risk block adjacent to confirm/sign CTA.

- **GC-04: External-domain exit context**
  - Required classes: L8
  - Trigger: first click to each third-party domain per session
  - Requirement: outbound notice with destination-domain disclosure.

## 3.2 `futarchy.ai` flow contexts

- **LAND-01: Landing CTA context**
  - Classes: L1, L2
  - Flow: anonymous discovery -> click into subdomain
  - Requirement: non-advice + risk-exposure pointer near primary CTA.

- **LAND-02: System status references (if present)**
  - Classes: L5, L9
  - Requirement: status reflects operational estimate, not execution guarantee.

- **LAND-03: Ecosystem/documentation outbound links**
  - Classes: L8
  - Requirement: external-control disclaimer on outbound action.

## 3.3 `townhall.futarchy.ai` flow contexts

- **TH-01: Proposal list/detail informational context**
  - Classes: L1, L6
  - Flow: browse and evaluate governance proposals
  - Requirement: governance outcomes are uncertain; timing may vary.

- **TH-02: Proposal publish/create (role-gated flow)**
  - Classes: L4, L6
  - Requirement: eligibility + responsibility acknowledgement before publish.

- **TH-03: Cross-link to market execution**
  - Classes: L2, L8
  - Requirement: warn on loss risk and third-party execution dependencies.

## 3.4 `fao.futarchy.ai` flow contexts

- **FAO-01: Treasury/holdings display context**
  - Classes: L5, L9
  - Requirement: displayed balances/valuations may be delayed or temporarily incomplete.

- **FAO-02: Quote -> sign -> submit flow**
  - Classes: L2, L3, L7
  - Requirement: loss/slippage/fee/finality warning before signature.

- **FAO-03: Wallet mismatch/error states**
  - Classes: L3
  - Requirement: user-responsibility reminder for chain selection/signature confirmation.

## 3.5 `markets.futarchy.ai` flow contexts

- **MK-01: Market browse/read context**
  - Classes: L2, L5
  - Requirement: market data is informational and may be delayed.

- **MK-02: Trade panel and simulation context**
  - Classes: L2, L3, L7
  - Requirement: pre-submit warning tied to min-received/slippage/fee assumptions.

- **MK-03: Finalized/closed market context**
  - Classes: L6
  - Requirement: clarify post-resolution interpretation limits.

- **MK-04: Assistive helper guidance**
  - Classes: L1
  - Requirement: helper output is non-advisory and non-guaranteed.

---

## 4) Jurisdiction and eligibility warning touchpoints (L4)

Minimum required touchpoints:

1. **Always-available legal hub entry point** on every surface.
2. **High-risk action gate** (trade/publish/treasury write) before execution.
3. **Session/account acknowledgement log** (where auth/session exists).
4. **Restriction events** (geoblock/sanctions/eligibility fail) with user-facing reason.
5. **Policy update re-consent gate** before further high-risk actions.

Eligibility dimensions must be configurable, not hardcoded copy:
- jurisdiction of residence/use
- sanctions/watchlist policy
- age and legal capacity
- entity vs individual participation rules

---

## 5) UX and implementation requirements

- Disclaimers must be contextual; footer-only placement is insufficient.
- High-risk warnings must be adjacent to action CTA (not hidden behind secondary link).
- Messaging must appear in anonymous and connected-wallet states where execution is possible.
- Mobile view cannot collapse or truncate mandatory risk text behind non-expanded panels.
- Accessibility:
  - warning blocks must be keyboard reachable
  - warning labels must be screen-reader announced
- Versioned policy acknowledgment events are required for auditability.

Minimum telemetry payload for acknowledgements:
- `policyId`
- `policyVersion`
- `surface`
- `flowId`
- `ackTimestampUtc`
- `sessionId` (or anonymous surrogate)
- `walletAddress` (if connected)

---

## 6) Open legal-policy questions for counsel follow-up

- **Q1:** jurisdiction list policy (blocked vs warned vs allowed)
- **Q2:** sanctions list authority/source and refresh cadence
- **Q3:** minimum age/legal capacity requirements and verification expectation
- **Q4:** entity/DAO participant treatment differences
- **Q5:** terminology restrictions by jurisdiction (e.g., “investment”, “yield”, “prediction”)
- **Q6:** required strictness of no-advice disclaimer per region
- **Q7:** liability framing for stale/index-lag/oracle-delay scenarios
- **Q8:** liability boundary wording for third-party integrations (wallets/swap venues/safe tools)
- **Q9:** acknowledgement retention period and storage location requirements
- **Q10:** mandatory re-consent triggers (copy changes, policy changes, jurisdiction changes)

These remain unresolved and must be reviewed by legal counsel before production copy sign-off.

---

## 7) MVP vs Post-MVP requirement split

**MVP (blocking requirements):**
- all contexts in section 3 for live MVP flows
- all jurisdiction/eligibility touchpoints in section 4 (items 1–4 minimum)
- versioned copy slot framework + acknowledgment telemetry fields

**Post-MVP (hardening):**
- dynamic jurisdiction-specific warning variants
- user-type variants (individual/entity) with policy branching
- automated policy rollout + forced re-consent orchestration

---

## 8) Acceptance mapping (T613)

- **Required disclaimer contexts mapped to flows:** section 3.
- **Jurisdiction/eligibility warning touchpoints listed:** section 4.
- **Open legal-policy questions captured for counsel follow-up:** section 6.
