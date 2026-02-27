# WEBREDO-M5-01 — Landing Narrative + Conversion Goals (`futarchy.ai`)

Date: 2026-02-26 UTC  
Task: T691  
Parent: T600 (META-5)  
Source: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## Objective

Define the landing-page narrative and measurable conversion goals so visitors are routed quickly and confidently to the right product surface:
- `townhall.futarchy.ai`
- `fao.futarchy.ai`
- `markets.futarchy.ai`

---

## 1) Landing narrative framework

## 1.1 Narrative promise

**Core message:** Futarchy is a governance + treasury + markets system, and `futarchy.ai` is the intent router that gets each user to the right place in one step.

Narrative pillars:
1. **Decide** (Townhall): create/evaluate governance proposals
2. **Allocate** (FAO): participate in treasury and sale mechanics
3. **Execute** (Markets): trade and manage market exposure

## 1.2 Hero copy intent

Hero should answer three questions in <5 seconds:
- What is this? → “Futarchy governance and markets platform”
- What can I do now? → “Govern, allocate, or trade”
- Where do I go? → “Pick Townhall, FAO, or Markets”

Primary CTA strategy:
- first-click routing by intent card, not generic “Enter app”
- each CTA includes short role-oriented descriptor

## 1.3 Information hierarchy

1. Hero + three destination cards (Townhall/FAO/Markets)
2. “How it works” mini-flow (governance lifecycle)
3. Live status/trust strip (system health + disclosures)
4. Supporting deep links (featured proposals/markets)

Narrative rule:
- clarity and routing speed over marketing density.

---

## 2) Target personas and intent mapping

## 2.1 Persona set

1. **Governance Operator**
   - Goal: create/review/track proposals and evaluation states
   - Primary destination: Townhall

2. **Treasury Participant**
   - Goal: understand token sale/holdings, participate in treasury actions
   - Primary destination: FAO

3. **Active Trader**
   - Goal: quickly reach trading terminal, evaluate liquidity/price, execute trades
   - Primary destination: Markets

4. **Researcher / Observer**
   - Goal: understand protocol status, browse proposals/markets without immediate execution
   - Primary destination: split by intent (Townhall details or Markets explore)

5. **Builder / Integrator / Auditor**
   - Goal: verify trust signals, docs, contracts, status, and transparency
   - Primary destination: trust/docs links, then Townhall/Markets context pages

## 2.2 Persona-to-intent matrix

- **Governance Operator**
  - intent: “Start or monitor proposal lifecycle”
  - CTA label: `Go to Townhall`

- **Treasury Participant**
  - intent: “Join sale / check treasury state / manage holdings”
  - CTA label: `Go to FAO`

- **Active Trader**
  - intent: “Trade now with minimal friction”
  - CTA label: `Go to Markets`

- **Researcher / Observer**
  - intent: “See live opportunities and governance context”
  - CTA labels: `View Live Proposals`, `Explore Live Markets`

- **Builder / Integrator / Auditor**
  - intent: “Verify protocol credibility and implementation”
  - CTA labels: `Read Docs`, `View Code`, `View Audits`

---

## 3) Conversion model

## 3.1 Primary conversion funnels (core business routing)

### Funnel A — Townhall route

`Landing view -> Townhall card impression -> Townhall CTA click -> Townhall session start`

Definition of converted user:
- reaches `townhall.futarchy.ai` and performs a meaningful session start event
  (e.g., proposal list loaded or proposal detail opened)

### Funnel B — FAO route

`Landing view -> FAO card impression -> FAO CTA click -> FAO session start`

Definition of converted user:
- reaches `fao.futarchy.ai` and triggers first meaningful interaction
  (e.g., wallet connect prompt opened, holdings panel loaded)

### Funnel C — Markets route

`Landing view -> Markets card impression -> Markets CTA click -> Markets session start`

Definition of converted user:
- reaches `markets.futarchy.ai` and triggers market session start
  (e.g., market list loaded or market detail opened)

## 3.2 Secondary conversion funnels (education + trust + recovery)

### Funnel D — How-it-works education

`Landing view -> How-it-works section viewed -> destination CTA click`

Goal:
- convert uncertain users after lifecycle education.

### Funnel E — Trust-assisted conversion

`Landing view -> Trust/disclosure interaction (audit/docs/status) -> destination CTA click`

Goal:
- reduce hesitation for safety-conscious users.

### Funnel F — Status-aware reroute

`Landing view -> status indicates degradation on target app -> user selects alternate viable route`

Goal:
- preserve user progress and avoid dead-end clicks during incidents.

---

## 4) Measurable KPI proposals

## 4.1 North-star KPI

- **Intent-to-destination conversion rate (IDCR)**
  - formula: `unique users who click a destination CTA / unique landing visitors`
  - tracked overall and by persona proxy (entry source + card selected)

## 4.2 Primary KPI set

1. **Route Conversion Rate by destination**
   - `Townhall_CVR`, `FAO_CVR`, `Markets_CVR`
   - target baseline proposal: >= 35% combined IDCR in first iteration

2. **Time to First Intent Click (TTFIC)**
   - median seconds from landing view to first destination CTA click
   - target: <= 12s median

3. **Post-click qualified session rate**
   - `% of CTA clickers who complete destination session-start event`
   - target: >= 85%

4. **Bounce rate from landing**
   - `% sessions with no meaningful interaction and exit`
   - target: < 40% initially, trending downward release-over-release

## 4.3 Secondary KPI set

1. **Education-assisted conversion lift**
   - conversion rate for users who viewed “How it works” vs those who did not

2. **Trust-assisted conversion lift**
   - conversion rate after trust-strip interaction vs no trust interaction

3. **Status-impact delta**
   - compare conversion when destination status is healthy vs degraded
   - measure effectiveness of reroute guidance

4. **Destination mix quality**
   - share of routed traffic by destination vs expected demand model
   - detects over/under-routing bias caused by copy/placement

## 4.4 Launch KPI thresholds (proposal)

Initial launch thresholds (first two release cycles):
- `Townhall_CVR` >= 10%
- `FAO_CVR` >= 8%
- `Markets_CVR` >= 15%
- Combined `IDCR` >= 35%
- `TTFIC` median <= 12s
- Post-click qualified session rate >= 85%

Escalation triggers:
- Combined `IDCR` drops below 25% for 24h
- Any destination post-click qualified session rate drops below 70%
- Bounce rate rises above 50% for two consecutive days

## 4.5 Instrumentation event proposals

Core events:
- `landing.view`
- `landing.card.impression` (`destination=townhall|fao|markets`)
- `landing.card.click` (`destination`, `cta_variant`, `status_at_click`)
- `landing.how_it_works.view`
- `landing.trust.interaction` (`type=audit|docs|code|risk|status`)
- `landing.deep_link.click` (`target_type=proposal|market|fao_panel`)
- `landing.route.reroute_suggested`
- `landing.route.reroute_taken`

Destination handoff confirmation events:
- `townhall.session.start`
- `fao.session.start`
- `markets.session.start`

Attribution dimensions:
- `source` (direct/referral/search/social/campaign)
- `region`, `device`, `language`, `wallet_connected`
- `network_health_state`

---

## 5) Routing and copy guardrails

1. Do not use ambiguous CTA text like “Start” without destination context.
2. Always include a one-line “best for” descriptor on each destination card.
3. If destination is degraded/critical, CTA must show warning and alternative route.
4. Never imply investment guarantees; include concise risk language near conversion controls.
5. Keep hero + primary card section visible without scroll on common desktop breakpoints.

---

## 6) Experiment backlog (post-v1 optimization)

1. CTA label test: role-based (“For Operators”) vs action-based (“Create Proposals”).
2. Card ordering test: dynamic by referrer intent vs static Townhall/FAO/Markets order.
3. Trust-strip placement test: above vs below fold.
4. Deep-link prominence test: show featured market/proposal in hero vs lower section.

Success metric for experiments:
- improve IDCR and reduce TTFIC without harming destination qualified-session rate.

---

## 7) Acceptance mapping (T691)

- **Target personas and intents mapped:** Section 2 defines personas and intent-specific routing CTAs.
- **Primary/secondary conversion funnels defined:** Section 3 defines three primary destination funnels and three secondary assist/recovery funnels.
- **Measurable KPI proposals included:** Section 4 specifies north-star, primary/secondary KPIs, formulas, event instrumentation, and baseline targets.
