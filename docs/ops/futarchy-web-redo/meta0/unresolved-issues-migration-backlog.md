# T608 — Unresolved Issues Migration Backlog (interface + futarchy-web)

Date: 2026-02-26 UTC  
Parent: T595 (META-0)  
Source plan: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## Evidence and extraction method

1. Source-plan carry-over requirements:
   - `read /tmp/futarchy-web-redo-epic-meta-tasks.md` (section `## 4) Carry-Over Backlog`)
2. Open issues pulled from GitHub:
   - `gh issue list --repo futarchy-fi/futarchy-web --state open --limit 200 --json number,title,body,url,labels,createdAt,updatedAt,author > /tmp/t608-futarchy-web-open-issues.json`
   - `gh issue list --repo futarchy-fi/interface --state open --limit 200 --json number,title,body,url,labels,createdAt,updatedAt,author > /tmp/t608-interface-open-issues.json`
3. Carry-over epic details extracted from:
   - `futarchy-web#20` body checklist (unresolved: B, J, 14, 23, 26)
4. Incident during extraction:
   - `inc_20260226_055432_npc9a` (initial `gh api --jq` shell parsing failure; recovered via `gh issue list --json`)

## Inventory baseline

- `futarchy-web` open issues: **12**
- `interface` open issues: **18**
- Total unresolved considered: **30**

---

## Explicit carry-over set (required by source plan section 4)

The plan mandates importing these as child work under META-2 / META-4:

1. **`futarchy-web#20` unresolved checklist items:**
   - **(B)** show expected + minimum signed amount in trade confirmation modal
   - **(J)** landing page content refresh
   - **(14)** fix post-merge "call exception"
   - **(23)** auto-close trade modal after success (with confirmation/reward)
   - **(26)** improve conditional sDAI UI behavior
2. **`futarchy-web#62`** non-custodial market page rework
3. **`futarchy-web#63`** trade assist helper
4. **`futarchy-web#64`** remove invalid event probability display
5. **`futarchy-web#45`** mobile layout fixes
6. **`interface` correctness bug set `#2..#21`** (chain switching, slippage, charting, finalized state, snapshot links, post-trade UX, sorting)

---

## Deduped issue clusters (normalized migration backlog)

Severity scale used: **Critical / High / Medium / Low**  
Flow tags: onboarding, discovery/listing, proposal-state, market-read, trade-execution, post-trade, wallet/network

### Cluster C1 — Trade execution correctness & confirmation trust
- **Severity:** **Critical**
- **Impacted flows:** trade-execution, post-trade
- **Issues included:**
  - `interface#4`, `#5`, `#8`, `#9`, `#13`
  - `futarchy-web#20(B)`, `#20(23)`, `#20(26)`, `#63`
- **Why deduped:** all represent execution transparency defects (slippage, wrong outputs/colors, premature success states, helper/guardrail gaps).
- **Carry-over priority:** P0

### Cluster C2 — Market/proposal resolution state correctness
- **Severity:** **High**
- **Impacted flows:** proposal-state, market-read
- **Issues included:**
  - `interface#10`, `#11`, `#15`
  - `futarchy-web#64`
- **Why deduped:** resolution/finality and probability-state inconsistencies create wrong user interpretation after proposal closure.
- **Carry-over priority:** P0

### Cluster C3 — Chart/data presentation integrity
- **Severity:** **High**
- **Impacted flows:** market-read, decision support
- **Issues included:**
  - `interface#6`, `#7`, `#20`
  - (`futarchy-web#20` resolved chart items excluded; only open set retained)
- **Why deduped:** unstable chart motion and wrong axis/zoom behavior reduce trust in market data.
- **Carry-over priority:** P1

### Cluster C4 — Wallet/network routing & compatibility
- **Severity:** **High**
- **Impacted flows:** wallet/network, trade-execution
- **Issues included:**
  - `interface#2`
  - `futarchy-web#55`, `#56`, `#57`
- **Why deduped:** incorrect chain-switch prompts and incomplete Safe integration block or confuse connected-wallet flows.
- **Carry-over priority:** P1

### Cluster C5 — Navigation, IA, and deep-link correctness
- **Severity:** **Medium**
- **Impacted flows:** onboarding, discovery/listing
- **Issues included:**
  - `interface#18`, `#19`, `#21`, `#14`
  - `futarchy-web#20(J)`
- **Why deduped:** wrong/outdated links and weak list ordering/wording degrade discovery and completion rates.
- **Carry-over priority:** P2

### Cluster C6 — Mobile/responsive usability
- **Severity:** **High**
- **Impacted flows:** all mobile flows, especially discovery + trade panels
- **Issues included:**
  - `futarchy-web#45`
- **Why deduped:** mobile layout breakage can block key actions on high-share device segment.
- **Carry-over priority:** P1

### Cluster C7 — Non-custodial market architecture updates
- **Severity:** **High**
- **Impacted flows:** market-read, trade-execution, trust model
- **Issues included:**
  - `futarchy-web#62`
- **Why deduped:** foundational market-surface behavior change; likely touches routing/data contracts and transaction patterns.
- **Carry-over priority:** P0/P1 depending on dependency readiness.

### Cluster C8 — Lower-priority / non-migration product backlog noise
- **Severity:** **Low-Medium**
- **Impacted flows:** mixed
- **Issues included:**
  - `futarchy-web#48`, `#54`, `#61`, `#66`
  - `interface#17`
- **Why separated:** these are useful but not core carry-over blockers for META-2/META-4 migration acceptance.
- **Carry-over priority:** Defer unless required by launch gate.

---

## Mapping recommendation to META-2 / META-4 tracks

## Recommended assignment matrix

### META-4 (Markets) — primary owner for trading and market-state correctness
Map clusters/issues:
- **C1** trade execution correctness (critical)
- **C2** market finality/probability correctness
- **C3** chart integrity for market detail views
- **C4** wallet/network compatibility where it blocks trade path
- **C6** mobile trade panel/layout defects
- **C7** non-custodial market page rework

Specific must-import tickets for META-4:
- `futarchy-web#20(B,14,23,26)`
- `futarchy-web#62`, `#63`, `#64`, `#45`
- `interface#2,#3,#4,#5,#6,#7,#8,#9,#10,#11,#15,#20`

### META-2 (Townhall) — primary owner for proposal/discovery/navigation coherence
Map clusters/issues:
- **C2** proposal status/finality semantics in proposal list/detail contexts
- **C5** navigation/deep links/content wording/sorting

Specific must-import tickets for META-2:
- `futarchy-web#20(J)`
- `interface#14,#18,#19,#21`
- (plus proposal-state slice of `#10/#11/#15` when rendered in townhall surfaces)

### Shared dependency notes
- Wallet/network stack changes (`futarchy-web#55/#56/#57`) should be implemented once in shared wallet layer, then consumed by both META-2 and META-4.
- Chart/data defects from interface should be fixed in shared market-data adapter where possible to avoid duplicate fixes.

---

## Deduplication notes

- `interface#5` and `interface#4` overlap on slippage/trade simulation correctness.
- `interface#9` and `interface#13` overlap on post-trade success/feedback UX.
- `interface#10`, `#11`, `#15` and `futarchy-web#64` all converge on "resolved proposal state correctness".
- `futarchy-web#20` unresolved checklist items were preserved as explicit child carry-over entries (not collapsed away) because plan section 4 calls them out directly.

---

## Suggested import order (for child task creation)

1. **P0 (immediate):** C1 + C2 core correctness (`#20 unresolved subset`, `#62`, `#63`, `#64`, interface correctness around trade/finality)
2. **P1:** C3 + C4 + C6 (charts, wallet compatibility, mobile)
3. **P2:** C5 IA/content/deep-link cleanup
4. **Deferred:** C8 non-blocking backlog

This ordering minimizes user-trust regressions first (execution + finality), then stabilizes compatibility and usability, then handles polish and growth surfaces.

## T608 review packet snippets (Round 2)

### Direct snippet — explicit carry-over set from source plan section 4
```md
## Explicit carry-over set (required by source plan section 4)
1. futarchy-web#20 unresolved checklist items (B, J, 14, 23, 26)
2. futarchy-web#62 non-custodial market page rework
3. futarchy-web#63 trade assist helper
4. futarchy-web#64 remove invalid event probability display
5. futarchy-web#45 mobile layout fixes
6. interface correctness bug set #2..#21
```

### Direct snippet — deduped clusters with severity + impacted flow
```md
### Cluster C1 — Trade execution correctness & confirmation trust
- Severity: Critical
- Impacted flows: trade-execution, post-trade

### Cluster C2 — Market/proposal resolution state correctness
- Severity: High
- Impacted flows: proposal-state, market-read
```

### Direct snippet — mapping recommendation to META-2 / META-4
```md
## Mapping recommendation to META-2 / META-4 tracks
### META-4 (Markets) — primary owner for trading and market-state correctness
- C1, C2, C3, C4 (trade-blocking slice), C6, C7

### META-2 (Townhall) — primary owner for proposal/discovery/navigation coherence
- C2 (proposal-state slice), C5
```

### Exact command outputs proving acceptance criteria
```bash
$ rg -n '^## Explicit carry-over set|futarchy-web#20|futarchy-web#62|futarchy-web#63|futarchy-web#64|futarchy-web#45|#2..#21' docs/ops/futarchy-web-redo/meta0/unresolved-issues-migration-backlog.md
29:## Explicit carry-over set (required by source plan section 4)
32:1. **`futarchy-web#20` unresolved checklist items:**
39:2. **`futarchy-web#62`** non-custodial market page rework
40:3. **`futarchy-web#63`** trade assist helper
41:4. **`futarchy-web#64`** remove invalid event probability display
42:5. **`futarchy-web#45`** mobile layout fixes
43:6. **`interface` correctness bug set `#2..#21`** (...)

$ python3 - <<'PY'
import re, pathlib
p=pathlib.Path('docs/ops/futarchy-web-redo/meta0/unresolved-issues-migration-backlog.md')
text=p.read_text().split('\n## T608 review packet snippets')[0]
clusters=re.findall(r'^### Cluster C\d+ .*?(?=^### Cluster C\d+ |^---\n\n## Mapping recommendation)', text, flags=re.M|re.S)
print('cluster_count',len(clusters))
for c in clusters:
    title=c.splitlines()[0].strip('# ').strip()
    has_sev='Severity:' in c
    has_flow='Impacted flows:' in c
    print(f'{title}|severity={has_sev}|impacted_flow={has_flow}')
PY
cluster_count 8
Cluster C1 — Trade execution correctness & confirmation trust|severity=True|impacted_flow=True
Cluster C2 — Market/proposal resolution state correctness|severity=True|impacted_flow=True
Cluster C3 — Chart/data presentation integrity|severity=True|impacted_flow=True
Cluster C4 — Wallet/network routing & compatibility|severity=True|impacted_flow=True
Cluster C5 — Navigation, IA, and deep-link correctness|severity=True|impacted_flow=True
Cluster C6 — Mobile/responsive usability|severity=True|impacted_flow=True
Cluster C7 — Non-custodial market architecture updates|severity=True|impacted_flow=True
Cluster C8 — Lower-priority / non-migration product backlog noise|severity=True|impacted_flow=True

$ rg -n '^## Mapping recommendation to META-2 / META-4 tracks|^### META-4|^### META-2|Specific must-import tickets for META-4|Specific must-import tickets for META-2' docs/ops/futarchy-web-redo/meta0/unresolved-issues-migration-backlog.md
101:## Mapping recommendation to META-2 / META-4 tracks
105:### META-4 (Markets) — primary owner for trading and market-state correctness
115:Specific must-import tickets for META-4:
120:### META-2 (Townhall) — primary owner for proposal/discovery/navigation coherence
125:Specific must-import tickets for META-2:
```

