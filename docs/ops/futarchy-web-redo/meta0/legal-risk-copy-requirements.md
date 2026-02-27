# T613 — Legal/Risk Copy & Disclaimer Requirements (No Final Legal Text)

Date: 2026-02-26 UTC  
Parent: T595 (META-0)  
Source plan: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## Purpose

Define **where** legal/risk communication must appear, **when** it must be shown, and **what class of warning** is required across all target surfaces.

This document does **not** draft final legal copy. It defines requirement structure for counsel-approved text insertion.

## Evidence context used

- Target surface split and scope: `/tmp/futarchy-web-redo-epic-meta-tasks.md`
- Current route/journey risks: `docs/ops/futarchy-web-redo/meta0/current-route-map-and-journeys.md`
- Dependency and operational risk profile: `docs/ops/futarchy-web-redo/meta0/prod-dependency-inventory.md`
- Acceptance/NFR framing:  
  - `docs/ops/futarchy-web-redo/meta0/subdomain-acceptance-criteria.md`  
  - `docs/ops/futarchy-web-redo/meta0/non-functional-requirements.md`

---

## 1) Disclaimer taxonomy (requirement classes)

All placements below must map to one or more classes:

- **L1 — Informational-only / no advice**
  - Clarify content is informational and not investment/legal/tax advice.
- **L2 — Risk of loss / volatility**
  - Explicitly state potential partial/total loss and high volatility.
- **L3 — Non-custodial responsibility**
  - User retains custody; user is responsible for wallet/network/transaction actions.
- **L4 — Eligibility / jurisdiction restrictions**
  - Access/use may be restricted by jurisdiction, sanctions, age, or local law.
- **L5 — Protocol/data dependency limitations**
  - Data freshness/availability and external infra dependencies may affect displayed info/timing.
- **L6 — Governance outcome uncertainty**
  - Proposal/market outcomes are uncertain; timelines and resolution may vary.
- **L7 — Fees/slippage/execution conditions**
  - Final execution may differ due to fees, liquidity, slippage, and network conditions.
- **L8 — Third-party links/services**
  - External links/services have separate terms/privacy and are outside direct control.
- **L9 — No guarantee / uptime limitation**
  - No uninterrupted availability guarantee; maintenance/degradation may occur.

---

## 2) Required disclaimer contexts mapped to flows

## 2.1 Cross-surface global placements

1. **Global footer/legal hub (all subdomains)**
   - Required classes: L1, L2, L4, L8, L9
   - Trigger: every page render
   - Requirement: persistent link to legal center + short-form risk banner snippet.

2. **First high-risk interaction gate (one-time per session)**
   - Required classes: L2, L3, L4
   - Trigger: first attempt to trade, submit proposal-affecting action, or execute treasury action
   - Requirement: acknowledgement checkpoint with timestamped consent event.

3. **Transaction confirmation surfaces**
   - Required classes: L2, L3, L7
   - Trigger: before final wallet signature
   - Requirement: concise warning block adjacent to confirm CTA.

4. **External link exits**
   - Required classes: L8
   - Trigger: click to third-party protocol/doc/tool
   - Requirement: outbound notice on first exit to each third-party domain per session.

---

## 2.2 `futarchy.ai` (Landing) contexts

- **Landing hero/product cards**
  - Classes: L1, L2
  - Flow: anonymous discovery -> subdomain entry
  - Requirement: non-advice + risk existence pointer near primary CTAs.

- **System-status/uptime references (if shown)**
  - Classes: L5, L9
  - Requirement: “status is operational estimate, not execution guarantee” note.

- **Outbound ecosystem links**
  - Classes: L8
  - Requirement: third-party responsibility notice.

---

## 2.3 `townhall.futarchy.ai` contexts

- **Proposal list/detail pages**
  - Classes: L1, L6
  - Flow: browse proposal -> evaluate status
  - Requirement: proposal outcomes uncertain; timelines may change.

- **Proposal creation/publish flow (post-MVP path but requirement now)**
  - Classes: L4, L6
  - Requirement: eligibility + legal responsibility statement prior to publish.

- **Market cross-link from proposal detail**
  - Classes: L2, L8
  - Requirement: warning that market participation carries loss risk and may involve third-party execution stack.

---

## 2.4 `fao.futarchy.ai` contexts

- **Treasury/holdings display**
  - Classes: L5, L9
  - Requirement: displayed values may lag; no guarantee of realtime completeness.

- **Buy/sell/ragequit quoting and confirmation**
  - Classes: L2, L3, L7
  - Flow: quote -> sign -> submit
  - Requirement: explicit loss/slippage/fee/network-finality notice before signature.

- **Wallet/network mismatch and error states**
  - Classes: L3
  - Requirement: user responsibility reminder for chain selection and signing behavior.

---

## 2.5 `markets.futarchy.ai` contexts

- **Market list/detail read views**
  - Classes: L2, L5
  - Requirement: informational market data; delays/inconsistencies can occur.

- **Trade panel + pre-submit simulation**
  - Classes: L2, L3, L7
  - Requirement: pre-submit warning tied to min-received/slippage/fee assumptions.

- **Finalized/closed market state**
  - Classes: L6
  - Requirement: clarify closed-state interpretation and limits of predictive relevance post-resolution.

- **Advanced helper/assistive strategy UI**
  - Classes: L1
  - Requirement: helper guidance is non-advisory and not a guarantee of outcome.

---

## 3) Jurisdiction / eligibility warning touchpoints

Minimum touchpoints where eligibility warnings (L4) must appear:

1. **Global legal hub + footer** (always visible link)
2. **First high-risk action gate** (trade/proposal publish/treasury action)
3. **Account/session-level acknowledgement record** (if auth/session present)
4. **Any geoblock or sanctions enforcement event**
   - must show user-facing restricted-access explanation
5. **Terms update requiring renewed acknowledgment**
   - gate high-risk actions until re-accepted

Eligibility dimensions to be parameterized (not hardcoded legal text):
- jurisdiction of residence/use
- sanctions/watchlist restrictions
- age/capacity requirement
- entity vs individual usage constraints

---

## 4) UX implementation requirements (copy behavior)

- Disclaimers must be **contextual** (not only buried in footer).
- High-risk warnings must be placed **adjacent to action CTA**, not only modal header/footer.
- Risk text must be visible in both anonymous and connected-wallet states where user can advance toward execution.
- Warning blocks must be mobile-safe (no hidden overflow behind collapsed sections).
- Acknowledgement events must be telemetry-backed with versioned policy id.

---

## 5) Open legal-policy questions for counsel follow-up

1. **Jurisdiction scope**
   - Which countries/regions are blocked, warned, or fully eligible?
2. **Sanctions handling policy**
   - What sanctions list source and update cadence are required?
3. **Age/capacity threshold**
   - What minimum age and verification expectations apply?
4. **Entity participation rules**
   - Are corporate/DAO participants subject to different terms?
5. **Terminology constraints**
   - Which terms (e.g., “prediction,” “investment,” “yield”) require qualified phrasing?
6. **Advice-disclaimer strictness**
   - Is “educational/informational only” sufficient globally, or jurisdiction-specific variants required?
7. **Data-accuracy liability framing**
   - Required scope for index lag / stale data / oracle-delay disclaimers?
8. **Third-party integration liability**
   - Required wording for Swapr/CowSwap/Safe/WalletConnect and similar dependencies?
9. **Record retention**
   - How long must policy acknowledgements be retained and where?
10. **Re-consent triggers**
   - What policy changes require forced re-acknowledgement before trading?

---

## 6) MVP vs Post-MVP requirement split

### MVP required
- All context mappings in section 2 for currently reachable flows.
- Jurisdiction/eligibility touchpoints 1–4 in section 3.
- Counsel-approved placeholder insertion framework (policy ids, versioned copy slots, ack logging).

### Post-MVP required
- Dynamic jurisdiction messaging by region.
- Fine-grained policy variants by user type (individual/entity).
- Automated legal copy version rollout + forced re-consent orchestration.

---

## 7) Acceptance checklist for T613

- Required disclaimer contexts mapped to flows: **Yes** (section 2)
- Jurisdiction/eligibility warning touchpoints listed: **Yes** (section 3)
- Open legal-policy questions captured for counsel: **Yes** (section 5)

## T613 review packet snippets (Round 2)

### Direct snippet — required disclaimer contexts mapped to flows
```md
## 2) Required disclaimer contexts mapped to flows
## 2.3 `townhall.futarchy.ai` contexts
- Proposal list/detail pages -> Classes: L1, L6
- Proposal creation/publish flow -> Classes: L4, L6

## 2.5 `markets.futarchy.ai` contexts
- Trade panel + pre-submit simulation -> Classes: L2, L3, L7
- Finalized/closed market state -> Classes: L6
```

### Direct snippet — jurisdiction/eligibility touchpoints
```md
## 3) Jurisdiction / eligibility warning touchpoints
1. Global legal hub + footer
2. First high-risk action gate
3. Account/session-level acknowledgement record
4. Geoblock/sanctions enforcement event
5. Terms update requiring renewed acknowledgment
```

### Direct snippet — open legal-policy questions for counsel follow-up
```md
## 5) Open legal-policy questions for counsel follow-up
1. Jurisdiction scope
2. Sanctions handling policy
...
10. Re-consent triggers
```

### Exact command outputs proving acceptance criteria
```bash
$ python3 - <<'PY'
import re, pathlib
p=pathlib.Path('docs/ops/futarchy-web-redo/meta0/legal-risk-copy-requirements.md')
text=p.read_text().split('\n## T613 review packet snippets')[0]
for sec in ['## 2.2 `futarchy.ai` (Landing) contexts','## 2.3 `townhall.futarchy.ai` contexts','## 2.4 `fao.futarchy.ai` contexts','## 2.5 `markets.futarchy.ai` contexts']:
    print(sec, sec in text)
classes=sorted(set(re.findall(r'Classes: (L[0-9](?:, L[0-9])*)', text)))
print('class_mappings_found', len(classes))
print('touchpoints_section_present', '## 3) Jurisdiction / eligibility warning touchpoints' in text)
q=re.findall(r'^\d+\. \*\*[^\n]+\*\*$', text.split('## 5) Open legal-policy questions for counsel follow-up')[1].split('---')[0], flags=re.M)
print('counsel_question_count', len(q))
PY
## 2.2 `futarchy.ai` (Landing) contexts True
## 2.3 `townhall.futarchy.ai` contexts True
## 2.4 `fao.futarchy.ai` contexts True
## 2.5 `markets.futarchy.ai` contexts True
class_mappings_found 11
touchpoints_section_present True
counsel_question_count 10

$ rg -n '^## 2\) Required disclaimer contexts mapped to flows|^## 3\) Jurisdiction / eligibility warning touchpoints|^## 5\) Open legal-policy questions for counsel follow-up|^## 7\) Acceptance checklist' docs/ops/futarchy-web-redo/meta0/legal-risk-copy-requirements.md | head -n 4
49:## 2) Required disclaimer contexts mapped to flows
146:## 3) Jurisdiction / eligibility warning touchpoints
176:## 5) Open legal-policy questions for counsel follow-up
215:## 7) Acceptance checklist for T613
```

