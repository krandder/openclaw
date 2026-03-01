# T608 — Unresolved Issues Migration Backlog (`interface` + `futarchy-web`)

Date: 2026-03-01 UTC  
Parent: T595 (META-0)  
Source plan: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## 1) Objective

Normalize open/unresolved issues into migration-ready clusters so META-2 (Townhall) and META-4 (Markets) can import the right work with minimal duplication.

---

## 2) Inputs and extraction basis

Source-plan requirement reference:
- `/tmp/futarchy-web-redo-epic-meta-tasks.md` section `4) Carry-Over Backlog`

Issue extraction basis (snapshot used in this backlog pass):
- `futarchy-fi/futarchy-web` open issues
- `futarchy-fi/interface` open issues
- explicit unresolved checklist items from `futarchy-web#20`

Backlog snapshot totals:
- `futarchy-web`: 12 open
- `interface`: 18 open
- total considered: 30

---

## 3) Explicit carry-over set (required by source plan section 4)

These items are mandatory carry-over and must appear as tracked child work:

1. `futarchy-web#20` unresolved checklist items:
   - (B) expected + minimum signed amount in trade confirmation modal
   - (J) landing page content refresh
   - (14) post-merge call-exception fix
   - (23) auto-close trade modal after success with confirmation/reward feedback
   - (26) conditional sDAI UI behavior improvements
2. `futarchy-web#62` non-custodial market page rework
3. `futarchy-web#63` trade assist helper
4. `futarchy-web#64` remove invalid event probability display
5. `futarchy-web#45` mobile layout fixes
6. `interface` correctness bug set `#2..#21` (chain switching, slippage, chart integrity, finalized-state correctness, snapshot links, post-trade UX, sorting)

---

## 4) Deduped migration clusters (severity + impacted user flow)

Severity scale: `Critical | High | Medium | Low`

## C1 — Trade execution correctness and confirmation trust
- Severity: **Critical**
- Impacted user flows: **trade execution**, **post-trade confirmation**
- Representative issues:
  - `interface#4,#5,#8,#9,#13`
  - `futarchy-web#20(B,#23,#26)`, `#63`
- Why clustered:
  - same failure mode family: quote/confirmation mismatch, unclear execution outcomes, weak user trust at signing/after-submit.

## C2 — Resolution/finality state correctness
- Severity: **High**
- Impacted user flows: **proposal-state interpretation**, **market-read correctness**
- Representative issues:
  - `interface#10,#11,#15`
  - `futarchy-web#64`
- Why clustered:
  - all concern incorrect display semantics once proposals/markets are finalized or resolved.

## C3 — Chart and market-data presentation integrity
- Severity: **High**
- Impacted user flows: **market evaluation**, **decision support before trading**
- Representative issues:
  - `interface#6,#7,#20`
- Why clustered:
  - axis stability/jitter/visual consistency defects are highly related and should ship as one quality wave.

## C4 — Wallet/network compatibility and chain routing
- Severity: **High**
- Impacted user flows: **wallet connect**, **trade start**, **chain switching**
- Representative issues:
  - `interface#2`
  - `futarchy-web#55,#56,#57`
- Why clustered:
  - same dependency domain (wallet and chain-state handling), shared fixes should be in one integration layer.

## C5 — Navigation, IA, and deep-link quality
- Severity: **Medium**
- Impacted user flows: **discovery**, **entry routing**, **proposal-to-market transitions**
- Representative issues:
  - `interface#14,#18,#19,#21`
  - `futarchy-web#20(J)`
- Why clustered:
  - route/wording/sorting friction affects discoverability but is less severe than execution-correctness defects.

## C6 — Mobile/responsive trade usability
- Severity: **High**
- Impacted user flows: **mobile browse**, **mobile trade panel**, **mobile confirmation**
- Representative issues:
  - `futarchy-web#45`
- Why clustered:
  - mobile layout breakage blocks completion on a large user segment.

## C7 — Non-custodial market architecture changes
- Severity: **High**
- Impacted user flows: **trade model trust**, **execution path semantics**
- Representative issues:
  - `futarchy-web#62`
- Why clustered:
  - this is structural/architectural work and should be treated as a dedicated migration stream.

## C8 — Lower-priority backlog noise (non-blocking for migration gates)
- Severity: **Low–Medium**
- Impacted user flows: mixed
- Representative issues:
  - `futarchy-web#48,#54,#61,#66`
  - `interface#17`
- Why clustered:
  - useful quality improvements but not first-order launch blockers.

---

## 5) Mapping recommendation to META-2 / META-4

## META-4 (Markets) — primary owner
Import clusters:
- C1 (trade correctness)
- C2 (market finality correctness)
- C3 (chart/data integrity)
- C4 (wallet/network trade-blocking slice)
- C6 (mobile trade UX)
- C7 (non-custodial market architecture)

Must-import issue set for META-4:
- `futarchy-web#20(B,14,23,26)`
- `futarchy-web#62,#63,#64,#45`
- `interface#2,#3,#4,#5,#6,#7,#8,#9,#10,#11,#15,#20`

## META-2 (Townhall) — primary owner
Import clusters:
- C2 proposal-state semantics slice (as rendered in governance lifecycle surfaces)
- C5 navigation/discovery/deep-link coherence

Must-import issue set for META-2:
- `futarchy-web#20(J)`
- `interface#14,#18,#19,#21`
- proposal-state rendering slice of `interface#10,#11,#15`

## Shared-platform note
Wallet/network fixes and data/chart consistency fixes should be implemented in shared packages where possible, then consumed by META-2 and META-4 to avoid duplicate regressions.

---

## 6) Suggested import order

- **P0 (immediate):** C1 + C2
- **P1:** C3 + C4 + C6 + C7
- **P2:** C5
- **Deferred:** C8

This order prioritizes trust-critical correctness (execution + finality), then compatibility and usability, then navigation polish.

---

## 7) Acceptance mapping (T608)

- **Includes explicit carry-over set from source plan section 4:** section 3.
- **Deduped issue clusters with severity + impacted user flow:** section 4.
- **Clear mapping recommendation to META-2/META-4 tracks:** section 5.
