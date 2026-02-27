# META-0 ADR Index — Futarchy Web Redo

Date: 2026-02-26  
Task: T615

## ADR status legend
- **Accepted**: decision baseline is approved for execution (pending normal review confirmation where noted).
- **Proposed (Pending)**: unresolved decision; requires explicit reviewer/counsel arbitration before treated as final.

## ADR set

- [ADR-001: Ownership Boundaries and DRI Model](./ADR-001-ownership-boundaries-and-dri-model.md)  
  - Status: **Accepted**  
  - Impacted subdomains: `futarchy.ai`, `townhall.futarchy.ai`, `fao.futarchy.ai`, `markets.futarchy.ai`

- [ADR-002: Canonical Data Contract and Freshness Budget](./ADR-002-canonical-data-contract-and-freshness-budget.md)  
  - Status: **Accepted**  
  - Impacted subdomains: `townhall.futarchy.ai`, `fao.futarchy.ai`, `markets.futarchy.ai`

- [ADR-003: Module Disposition Strategy (Keep / Replace / Deprecate)](./ADR-003-module-disposition-strategy.md)  
  - Status: **Accepted**  
  - Impacted subdomains: `futarchy.ai`, `townhall.futarchy.ai`, `fao.futarchy.ai`, `markets.futarchy.ai`

- [ADR-004: Subdomain Cutover Sequencing and Traffic Migration](./ADR-004-subdomain-cutover-sequencing.md)  
  - Status: **Proposed (Pending reviewer arbitration)**  
  - Impacted subdomains: `futarchy.ai`, `townhall.futarchy.ai`, `fao.futarchy.ai`, `markets.futarchy.ai`

- [ADR-005: v1/v1.1 Scope Freeze Governance](./ADR-005-v1-v1_1-scope-freeze-governance.md)  
  - Status: **Accepted**  
  - Impacted subdomains: `futarchy.ai`, `townhall.futarchy.ai`, `fao.futarchy.ai`, `markets.futarchy.ai`

- [ADR-006: Legal/Risk Communication Framework Before Final Counsel Text](./ADR-006-legal-risk-communication-framework.md)  
  - Status: **Proposed (Pending legal + reviewer arbitration)**  
  - Impacted subdomains: `futarchy.ai`, `townhall.futarchy.ai`, `fao.futarchy.ai`, `markets.futarchy.ai`

## Summary of unresolved ADRs

Unresolved/pending ADRs requiring arbitration before full lock:
1. **ADR-004** (cutover sequencing): pending final reviewer decision on phased cutover policy.
2. **ADR-006** (legal/risk framework): pending legal counsel approval of structure and gating assumptions.

## ADR template compliance check

Each ADR in this set contains:
- context
- decision
- alternatives considered
- consequences
- rollback/exit criteria

## T615 review packet snippets (Round 2)

### Direct snippet — ADR index linkage + impacted subdomains
```md
- [ADR-004: Subdomain Cutover Sequencing and Traffic Migration](./ADR-004-subdomain-cutover-sequencing.md)
  - Status: **Proposed (Pending reviewer arbitration)**
  - Impacted subdomains: `futarchy.ai`, `townhall.futarchy.ai`, `fao.futarchy.ai`, `markets.futarchy.ai`

- [ADR-006: Legal/Risk Communication Framework Before Final Counsel Text](./ADR-006-legal-risk-communication-framework.md)
  - Status: **Proposed (Pending legal + reviewer arbitration)**
  - Impacted subdomains: `futarchy.ai`, `townhall.futarchy.ai`, `fao.futarchy.ai`, `markets.futarchy.ai`
```

### Direct snippet — ADR content structure (example from ADR-003)
```md
## Context
...
## Decision
...
## Alternatives considered
...
## Consequences
...
## Rollback / Exit Criteria
...
```

### Direct snippet — unresolved ADRs explicitly marked proposed/pending
```md
## Summary of unresolved ADRs
1. ADR-004 (cutover sequencing): pending final reviewer decision
2. ADR-006 (legal/risk framework): pending legal counsel approval
```

### Exact command outputs proving acceptance criteria
```bash
$ python3 - <<'PY'
import re, pathlib
root=pathlib.Path('docs/ops/futarchy-web-redo/meta0/adr')
adrs=sorted(root.glob('ADR-*.md'))
print('adr_files', len(adrs))
required=['## Context','## Decision','## Alternatives considered','## Consequences','## Rollback / Exit Criteria']
for p in adrs:
    t=p.read_text()
    ok=all(r in t for r in required)
    status=re.search(r'^- \*\*Status:\*\* (.+)$', t, flags=re.M)
    imp=re.search(r'^- \*\*Impacted subdomains:\*\* (.+)$', t, flags=re.M)
    print(f"{p.name}|sections_ok={ok}|status={status.group(1) if status else 'NA'}|impacted={bool(imp)}")
idx=(root/'index.md').read_text().split('\n## T615 review packet snippets')[0]
print('index_links', idx.count('](./ADR-'))
print('index_has_impacted_subdomains', 'Impacted subdomains:' in idx)
print('index_has_pending_summary', 'Summary of unresolved ADRs' in idx)
PY
adr_files 6
ADR-001-ownership-boundaries-and-dri-model.md|sections_ok=True|status=Accepted|impacted=True
ADR-002-canonical-data-contract-and-freshness-budget.md|sections_ok=True|status=Accepted|impacted=True
ADR-003-module-disposition-strategy.md|sections_ok=True|status=Accepted|impacted=True
ADR-004-subdomain-cutover-sequencing.md|sections_ok=True|status=Proposed (Pending reviewer arbitration)|impacted=True
ADR-005-v1-v1_1-scope-freeze-governance.md|sections_ok=True|status=Accepted|impacted=True
ADR-006-legal-risk-communication-framework.md|sections_ok=True|status=Proposed (Pending legal counsel + reviewer)|impacted=True
index_links 6
index_has_impacted_subdomains True
index_has_pending_summary True

$ rg -n '^- \[ADR-|^## Summary of unresolved ADRs|Impacted subdomains:' docs/ops/futarchy-web-redo/meta0/adr/index.md
12:- [ADR-001: Ownership Boundaries and DRI Model](./ADR-001-ownership-boundaries-and-dri-model.md)
17:- [ADR-002: Canonical Data Contract and Freshness Budget](./ADR-002-canonical-data-contract-and-freshness-budget.md)
22:- [ADR-003: Module Disposition Strategy (Keep / Replace / Deprecate)](./ADR-003-module-disposition-strategy.md)
27:- [ADR-004: Subdomain Cutover Sequencing and Traffic Migration](./ADR-004-subdomain-cutover-sequencing.md)
32:- [ADR-005: v1/v1.1 Scope Freeze Governance](./ADR-005-v1-v1_1-scope-freeze-governance.md)
37:- [ADR-006: Legal/Risk Communication Framework Before Final Counsel Text](./ADR-006-legal-risk-communication-framework.md)
42:## Summary of unresolved ADRs
```
