# T606 — Current Route Map + User Journeys (app.futarchy.fi)

Date: 2026-02-26 UTC  
Parent: T595 (META-0)  
Source plan: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## Evidence references

- **R1** Route extraction from Next pages tree:
  - `python route extractor over /home/ubuntu/repos/futarchy-fi/futarchy-web/src/pages`
  - Result: 17 routes.
- **R2** Route existence check:
  - `HAS_/company False`, `HAS_/documentation False`
- **R3** Landing page route link evidence:
  - `src/components/futarchyFi/landingPage/LandingPage.jsx:483` → `href="/company"`
- **R4** Proposals card link evidence:
  - `src/components/futarchyFi/proposalsList/cards2/ProposalsCard.jsx:141` → `href="/documentation"`
- **R5** Company → milestones transition evidence:
  - `src/components/futarchyFi/companyList/cards/deafultCards/CompaniesCard.jsx` (href to `/milestones?company_id=...`)
  - `src/components/futarchyFi/companyList/page/CompaniesPage.jsx:160` (`window.location.href = /milestones?...`)
- **R6** Milestones state logic:
  - `src/pages/milestones.js` (defaults `company_id` to `9`, hash toggles between proposals and market showcase)
- **R7** Market route behavior:
  - `src/pages/market.js` redirects empty-query route to `/markets/${DEFAULT_PROPOSAL_ID}`
- **R8** Dynamic market route behavior:
  - `src/pages/markets/[address].js` with `fallback: false` and explicit not-found handling when config missing
- **R9** Query-key inconsistency evidence:
  - `FireTheCeoPromoBanner.jsx` uses `query: { proposal: ... }`
  - `EventHighlightCard.jsx` uses `/market?proposalId=...`
  - `MarketPageShowcase.jsx` comment: URL param `proposalId`

---

## Route catalog (current pages router)

Extracted route set (17):

- `/`
- `/ai-assistant`
- `/companies`
- `/fire-the-ceo`
- `/gnosis/milestones`
- `/gnosis/milestones/gnosis-milestone-0`
- `/market`
- `/markets`
- `/markets/[address]`
- `/markets/new`
- `/milestones`
- `/new-design`
- `/new-design/[marketId]`
- `/parallels`
- `/refactor`
- `/rpc-diagnostics`
- `/supabase`

### Notable non-routes still linked in UI

- `/company` (linked from landing page, not present in route catalog)
- `/documentation` (linked from proposals card, not present in route catalog)

---

## Stateful route variants (anonymous vs connected)

### Global wallet states used by key market journeys

1. **Anonymous (wallet disconnected)**
   - Can browse most routes and market/proposal listings.
   - Trade/history actions prompt connect flow.

2. **Connected wallet on supported network**
   - Full interactive journey (trading, balances, proposal actions where enabled).

3. **Connected wallet on unsupported network**
   - Wrong-network UI path appears on market interactions (WrongNetworkModal path in market stack).

### Route-level stateful notes

- `/`
  - Entry landing experience; CTA currently points to `/company` (non-route).
- `/companies`
  - Anonymous: browse org cards/highlights and navigate to milestones/markets.
  - Connected: same browsing + owner badge/edit controls on company cards when owner match.
- `/milestones?company_id=...`
  - Anonymous: proposal/milestone browsing.
  - Connected: same browsing + deeper interaction once entering market route.
  - Special state behavior: missing `company_id` defaults to `9` (Gnosis).
  - Hash state (`#milestone`/`#market`) changes rendered component.
- `/market?...`
  - If no query params: auto-redirects to default market address.
  - Query-driven market showcase route.
- `/markets/[address]`
  - Static-config gated route; unknown/unconfigured market gives not-found path.
  - Connected/unsupported chain state handled by market UI.
- `/new-design` and `/new-design/[marketId]`
  - Anonymous and connected variants exist; includes wallet connect state and wrong-network state.

---

## Top user journeys (current)

## Journey A — Anonymous discovery from landing
- **Entry:** `/`
- **Expected flow:** landing → company/proposal discovery → market detail.
- **Observed current path:** landing contains `/company` link (non-route), so intended path dead-ends unless user manually goes to `/companies`.
- **Exit points:**
  - intended: `/companies` (manual or alternate nav)
  - failure exit: 404/non-route (`/company`)
- **Dead-end:** **Yes** (`/company`)

## Journey B — Company browse to milestone/proposal list
- **Entry:** `/companies`
- **Flow:** select company card/highlight → `/milestones?company_id=<id>`
- **Stateful variants:**
  - anonymous: read-only browse
  - connected owner: company edit affordance appears
- **Exit points:**
  - proposal list consumption
  - onward to market detail via proposal card links
- **Dead-end:** Low, but depends on downstream proposal links.

## Journey C — Milestones to market detail
- **Entry:** `/milestones?company_id=<id>`
- **Flow:** proposals list card → market URL (`/market?...` or `/markets/<id>`)
- **Stateful variants:**
  - hash-driven switch can jump directly to market showcase
  - missing company_id silently defaults to company 9
- **Exit points:**
  - active market detail
  - fallback/default market if query missing in `/market`
- **Dead-end:** Medium risk due to silent defaults and mixed query conventions.

## Journey D — Direct market entry (shared links)
- **Entry:** `/markets/[address]` or `/market?...`
- **Flow:** load market showcase, then connect wallet for trading if needed.
- **Stateful variants:**
  - anonymous: view-only + connect prompts
  - connected supported chain: full actions
  - connected unsupported chain: wrong-network modal path
- **Exit points:**
  - successful trade flow
  - not-found/unconfigured address path
- **Dead-end:** Possible when address is unknown/unconfigured due to static route constraints.

## Journey E — Proposal docs / create-new branch
- **Entry:** proposal cards and proposal list actions
- **Flow:** links include `/documentation` and `/markets/new`.
- **Observed:** `/documentation` is a non-route in current catalog.
- **Exit points:**
  - `/markets/new` creation flow (exists)
  - `/documentation` dead-end
- **Dead-end:** **Yes** (`/documentation`)

---

## Known UX friction points (clearly labeled)

1. **FRICTION-1 (High): Landing CTA points to non-existent route**
   - `href="/company"` but `/company` route does not exist.
   - User impact: first-touch acquisition path can 404/dead-end.

2. **FRICTION-2 (High): Proposal card links to non-existent `/documentation`**
   - Route absent from pages catalog.
   - User impact: docs/intent path breaks from proposal surfaces.

3. **FRICTION-3 (Medium): Mixed query key conventions for market deep links**
   - `proposal` vs `proposalId` in different components.
   - User impact: brittle deep-linking and harder analytics/journey attribution.

4. **FRICTION-4 (Medium): Silent defaulting in `/milestones` and `/market`**
   - Missing `company_id` defaults to 9.
   - Empty `/market` auto-redirects to default proposal.
   - User impact: intent mismatch (user lands in unexpected context).

5. **FRICTION-5 (Medium): Static-only dynamic market paths (`fallback: false`)**
   - Unconfigured market addresses cannot render dynamically.
   - User impact: shared links to new/unknown markets produce not-found experience.

---

## Summary

Current route surface is broad but has two concrete dead-end links (`/company`, `/documentation`) and several state-driven friction points (query mismatch, silent defaults, static market path constraints). These issues should be treated as migration blockers for clean WEBREDO journey parity.
