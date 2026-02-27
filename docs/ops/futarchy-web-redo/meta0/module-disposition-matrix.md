# T610 — Keep / Replace / Deprecate Matrix by Module

Date: 2026-02-26 UTC  
Parent: T595 (META-0)  
Source plan: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## Decision rubric

- **Keep**: retain as primary module, harden where needed.
- **Replace**: build/introduce successor path and migrate traffic/state.
- **Deprecate**: freeze and retire after successor is stable.

Effort scale:
- **S** (days), **M** (1-3 weeks), **L** (1-2 months), **XL** (>2 months)

## Evidence basis

- **P1**: Source plan module split + META-0 objective (`/tmp/futarchy-web-redo-epic-meta-tasks.md`)
- **R1**: Repo ownership/criticality map (`docs/ops/futarchy-web-redo/meta0/repo-ownership-map.md`)
- **D1**: Production dependency confidence (`docs/ops/futarchy-web-redo/meta0/prod-dependency-inventory.md`)
- **U1**: Route/journey friction inventory (`docs/ops/futarchy-web-redo/meta0/current-route-map-and-journeys.md`)
- **B1**: Open-issue carry-over clustering (`docs/ops/futarchy-web-redo/meta0/unresolved-issues-migration-backlog.md`)
- **F1**: Recovery/detector baseline risks (`docs/ops/recovery/failure-taxonomy.md`, `docs/ops/recovery/detector-inventory.csv`)

---

## Frontend modules

### FE-1 — `futarchy-fi/interface` (legacy market frontend)
- **Disposition:** **Deprecate**
- **Rationale:** Overlaps with `futarchy-web` and carries large unresolved correctness backlog; dual-frontend ownership is a known risk. (R1, B1)
- **Reliability risk if kept as primary:** High (trade correctness/chart/finality defects in open issue set).
- **Migration effort:** **M** (drain traffic + preserve deep links)
- **Dependency blockers:** markets replacement parity for top flows; redirect plan for live URLs.

### FE-2 — `futarchy-fi/futarchy-web` (current app lineage)
- **Disposition:** **Keep (as migration base), then split by subdomain**
- **Rationale:** Contains active routes and unresolved backlog explicitly called into META-2/META-4 carry-over. (P1, U1, B1)
- **Reliability risk:** Medium-High until carry-over P0/P1 clusters are resolved.
- **Migration effort:** **L**
- **Dependency blockers:** shared wallet/data contracts and market-state fixes.

### FE-3 — Market terminal UI module (inside `futarchy-web`, future `markets.futarchy.ai`)
- **Disposition:** **Replace (targeted rewrite)**
- **Rationale:** Plan explicitly defines markets as a lean terminal redo; non-custodial rework and trade-assist are open carry-over items. (P1, B1)
- **Reliability risk:** Critical if old execution UX is retained.
- **Migration effort:** **L/XL**
- **Dependency blockers:** data-plane correctness (candles/registry), wallet state machine, quote/simulation parity.

### FE-4 — Townhall governance surface (`townhall.futarchy.ai`)
- **Disposition:** **Replace**
- **Rationale:** Current surface redirects to auth/login shell and lacks target governance feature set. (P1)
- **Reliability risk:** Medium (feature absence, unclear auth coupling).
- **Migration effort:** **L**
- **Dependency blockers:** proposal data contract, auth/session model, lifecycle status APIs.

### FE-5 — `futarchy-fi/fao_interface` (`fao.futarchy.ai` app)
- **Disposition:** **Keep (promote) with hardening**
- **Rationale:** Intended destination app for FAO portal; separate from static FAO/site stub. (R1)
- **Reliability risk:** Medium due to ownership/ops gaps.
- **Migration effort:** **M/L**
- **Dependency blockers:** DNS provisioning, contract-read/write QA, treasury/health instrumentation.

### FE-6 — Landing routes/content in current market app
- **Disposition:** **Replace into canonical `futarchy.ai` hub**
- **Rationale:** current route map has dead-end links (`/company`, `/documentation`) and split-intent confusion. (U1)
- **Reliability risk:** Medium (conversion/journey breakage).
- **Migration effort:** **M**
- **Dependency blockers:** destination subdomain readiness + routing governance.

---

## Contracts modules

### SC-1 — `futarchy-fi/FAO` core contracts
- **Disposition:** **Keep**
- **Rationale:** Upstream dependency for all target apps; replacing contracts during web redo is high-risk/high-cost. (R1)
- **Reliability risk:** High if modified without strict release gates.
- **Migration effort:** **M** (hardening + compatibility verification, not rewrite)
- **Dependency blockers:** explicit contract owner/approver policy; deterministic deployment registry.

### SC-2 — Orchestrator deploy/control scripts (`futarchy-orchestrator`)
- **Disposition:** **Replace (incremental control-plane refactor)**
- **Rationale:** critical deployment coupling with unclear ownership; needs safer release controls. (R1, D1)
- **Reliability risk:** High if current implicit process continues.
- **Migration effort:** **M/L**
- **Dependency blockers:** canonical environment/address registry, approval workflow, rollback automation.

---

## Data modules

### DA-1 — Checkpoint indexers (`futarchy-subgraphs`)
- **Disposition:** **Keep with major hardening**
- **Rationale:** foundational data source for registry/candles and all user-facing surfaces; no drop-in substitute today. (D1, R1)
- **Reliability risk:** High (ownership + SLA gaps).
- **Migration effort:** **M/L**
- **Dependency blockers:** owner/on-call assignment, synthetic probes, lag/failure SLOs.

### DA-2 — Charts/market data API (`futarchy-charts`)
- **Disposition:** **Replace (internals) while keeping API contract stable**
- **Rationale:** Candles confidence currently red; legacy fallback paths are broken; service should be refactored behind stable interface. (D1)
- **Reliability risk:** Critical for trading UX.
- **Migration effort:** **L**
- **Dependency blockers:** checkpoint reliability improvements, contract for query semantics, performance SLO tests.

### DA-3 — Supabase-backed app data paths
- **Disposition:** **Keep temporarily, evaluate selective replacement**
- **Rationale:** Active dependency with unclear ownership and no dedicated monitor; immediate removal is risky during migration. (D1)
- **Reliability risk:** Medium.
- **Migration effort:** **M**
- **Dependency blockers:** data ownership decision, schema contract inventory, fallback read model.

---

## Infra / platform modules

### IF-1 — Domain topology (`futarchy.ai`, `townhall`, `fao`, `markets`)
- **Disposition:** **Replace (new explicit routing + DNS provisioning)**
- **Rationale:** `fao` and `markets` unresolved, `townhall` currently auth-redirect shell; target split is explicit in plan. (P1)
- **Reliability risk:** High if cutover is ad hoc.
- **Migration effort:** **M**
- **Dependency blockers:** TLS/DNS automation, rollout sequencing, health checks per subdomain.

### IF-2 — Hosting runtime for frontends (Vercel/self-host mix)
- **Disposition:** **Keep runtime class, replace deployment model to app-isolated pipelines**
- **Rationale:** current hosting works but lacks explicit per-app reliability ownership/SLOs. (D1)
- **Reliability risk:** Medium-High.
- **Migration effort:** **M/L**
- **Dependency blockers:** CI/CD templates, environment isolation, rollback playbooks.

### IF-3 — Wallet connectivity stack (RainbowKit/Wagmi/WalletConnect/Safe)
- **Disposition:** **Keep core stack, replace integration architecture (shared package)**
- **Rationale:** connector diversity is good, but issue backlog shows network/safe integration defects. (D1, B1)
- **Reliability risk:** High on trade-critical flows.
- **Migration effort:** **M**
- **Dependency blockers:** shared transaction engine + unified chain-state handling.

### IF-4 — Recovery/ops watchdog + task executor health loop
- **Disposition:** **Keep with detector expansion**
- **Rationale:** existing automation is valuable baseline but lacks owner clarity and some stale/cron/exporter detectors. (F1)
- **Reliability risk:** Medium.
- **Migration effort:** **S/M**
- **Dependency blockers:** owner assignment, detector-to-service mapping, incident lifecycle instrumentation.

---

## Unresolved decisions for reviewer arbitration

1. **AD-1: Interface sunset timing**
   - Decision needed: immediate freeze + redirect vs phased coexistence.
   - Why unresolved: migration parity for legacy links is not yet complete.

2. **AD-2: Supabase long-term role**
   - Decision needed: keep as durable source vs replace with unified indexed read model.
   - Why unresolved: schema ownership and query consumers not fully enumerated.

3. **AD-3: Charts service strategy**
   - Decision needed: refactor in place vs rebuild service and swap behind compatibility layer.
   - Why unresolved: reliability is red, but replacement cost is high.

4. **AD-4: Townhall auth model**
   - Decision needed: keep centralized auth redirect pattern vs embed wallet/session model directly in Townhall app.
   - Why unresolved: current implementation is a login shell, not product flow.

5. **AD-5: Orchestrator governance**
   - Decision needed: retain current orchestrator repo with policy overlays vs replace with stricter deployment control plane.
   - Why unresolved: release approval/ownership model is not formalized.

6. **AD-6: Hosting target standardization**
   - Decision needed: single-provider hosting policy vs mixed self-host/provider strategy by surface.
   - Why unresolved: current docs indicate mixed paths; SLO ownership unclear.

---

## Recommended adoption order

1. Lock arbitration decisions AD-1..AD-6.
2. Execute **replace/deprecate** fronts first for user-facing correctness risk (`FE-1`, `FE-3`, `FE-4`).
3. In parallel harden core keep modules with highest blast radius (`SC-1`, `DA-1`, `IF-4`).
4. Finalize infra cutover (`IF-1`, `IF-2`) only after Markets/Townhall minimum parity gates pass.

## T610 review packet snippets (Round 2)

### Direct snippet — matrix spans frontend/contracts/data/infra
```md
## Frontend modules
### FE-1 ...
...

## Contracts modules
### SC-1 ...
...

## Data modules
### DA-1 ...
...

## Infra / platform modules
### IF-1 ...
...
```

### Direct snippet — each decision includes risk/effort/blockers
```md
### FE-3 — Market terminal UI module ...
- **Disposition:** **Replace (targeted rewrite)**
- **Reliability risk:** Critical if old execution UX is retained.
- **Migration effort:** **L/XL**
- **Dependency blockers:** data-plane correctness (candles/registry), wallet state machine, quote/simulation parity.
```

### Direct snippet — unresolved decisions for reviewer arbitration
```md
## Unresolved decisions for reviewer arbitration
1. **AD-1: Interface sunset timing**
2. **AD-2: Supabase long-term role**
3. **AD-3: Charts service strategy**
4. **AD-4: Townhall auth model**
5. **AD-5: Orchestrator governance**
6. **AD-6: Hosting target standardization**
```

### Exact command outputs proving acceptance criteria
```bash
$ rg -n '^## Frontend modules|^## Contracts modules|^## Data modules|^## Infra / platform modules' docs/ops/futarchy-web-redo/meta0/module-disposition-matrix.md
27:## Frontend modules
73:## Contracts modules
91:## Data modules
116:## Infra / platform modules

$ python3 - <<'PY'
import re, pathlib
p=pathlib.Path('docs/ops/futarchy-web-redo/meta0/module-disposition-matrix.md')
text=p.read_text().split('\n## T610 review packet snippets')[0]
heads=list(re.finditer(r'^### ([A-Z]{2}-\d+) .*$', text, flags=re.M))
print('module_count', len(heads))
for i,h in enumerate(heads):
    code=h.group(1)
    start=h.start()
    end=heads[i+1].start() if i+1<len(heads) else text.find('\n## Unresolved decisions for reviewer arbitration')
    block=text[start:end]
    print(f"{code}|risk={'Reliability risk' in block}|effort={'Migration effort:' in block}|blockers={'Dependency blockers:' in block}")
PY
module_count 15
FE-1|risk=True|effort=True|blockers=True
FE-2|risk=True|effort=True|blockers=True
FE-3|risk=True|effort=True|blockers=True
FE-4|risk=True|effort=True|blockers=True
FE-5|risk=True|effort=True|blockers=True
FE-6|risk=True|effort=True|blockers=True
SC-1|risk=True|effort=True|blockers=True
SC-2|risk=True|effort=True|blockers=True
DA-1|risk=True|effort=True|blockers=True
DA-2|risk=True|effort=True|blockers=True
DA-3|risk=True|effort=True|blockers=True
IF-1|risk=True|effort=True|blockers=True
IF-2|risk=True|effort=True|blockers=True
IF-3|risk=True|effort=True|blockers=True
IF-4|risk=True|effort=True|blockers=True

$ rg -n '^## Unresolved decisions for reviewer arbitration|^\d+\. \*\*AD-' docs/ops/futarchy-web-redo/meta0/module-disposition-matrix.md
148:## Unresolved decisions for reviewer arbitration
150:1. **AD-1: Interface sunset timing**
154:2. **AD-2: Supabase long-term role**
158:3. **AD-3: Charts service strategy**
162:4. **AD-4: Townhall auth model**
166:5. **AD-5: Orchestrator governance**
170:6. **AD-6: Hosting target standardization**
```

