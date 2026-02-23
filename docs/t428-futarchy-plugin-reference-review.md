# T428 — Futarchy plugin reference from Alex Leutenegger post

Date: 2026-02-18 (UTC)
Source reviewed:
- https://x.com/a_leutenegger/status/2024117878774009927?s=46 (fetched via `r.jina.ai/http://...` mirror for readable text)

## What the post actually says
Quoted post text:
> "Very open to have a 3rd party build a futarchy plugin on OSx. We don't have the capacity on the X team to do it short-term."

Interpretation:
- This is a willingness signal from Snapshot X side, not a technical implementation spec.
- No architecture, API, or contract-level integration details are included in the post itself.

## Immediate implications for FAO/Townhall roadmap
1. Confirms external openness to a third-party futarchy plugin path.
2. Does **not** reduce technical uncertainty by itself.
3. We should treat this as a product-level green light, pending technical scoping against Snapshot X strategy/plugin surfaces.

## Risks / unknowns still unresolved
- Exact plugin surface in Snapshot X (execution strategy hooks, validation hooks, lifecycle boundaries).
- Deployment ownership and upgrade rights for third-party plugin contracts.
- Security responsibility split (core protocol vs plugin maintainer).
- Governance UX and trust assumptions if plugin is optional/space-specific.

## Concrete technical artifact found (internal repo evidence)
Located reusable futarchy stack in local `repos/futarchy-fi/interface` codebase:
- `abis/FutarchyFactory.json` — proposal creation flow, Reality question wiring, Wrapped1155 tokenization, and market factory semantics.
- `abis/FutarchyRouter.json` — split/merge/redeem execution path and collateral handling for outcomes.
- `swapr/algebra-cli.js` + `swapr/README*.md` — operational automation layer for pool setup/liquidity workflows.

### Architecture extracted from those artifacts
1. **Market creation layer**: `FutarchyFactory` creates proposal instances + Realitio question + CTF condition.
2. **Execution layer**: `FutarchyRouter` mediates split/merge/redeem and outcome token wrapping.
3. **Ops automation layer**: swapr scripts generate/call pool provisioning payloads and can automate post-creation liquidity operations.

### Likely Snapshot X plugin integration points (candidate)
- Proposal lifecycle trigger (when a proposal enters futarchy mode).
- Execution-gate hook to require/verify futarchy market readiness before enabling final execution.
- Resolution hook mapping resolved Realitio/CTF result into allowed execution outcomes.

## Applicability to FAO/Townhall roadmap
- **High reuse potential** for the futarchy core primitives (factory/router + automation playbooks).
- **Main gap** remains OSx/Snapshot plugin ABI and lifecycle contracts; current artifacts are strong domain primitives but not yet direct plugin glue.
- **Recommended path**: treat these contracts/scripts as execution backend and build a thin adapter plugin around Snapshot X extension points.

## Risks / unknowns still unresolved
- Exact plugin surface in Snapshot X (execution strategy hooks, validation hooks, lifecycle boundaries).
- Deployment ownership and upgrade rights for third-party plugin contracts.
- Security responsibility split (core protocol vs plugin maintainer).
- Governance UX and trust assumptions if plugin is optional/space-specific.

## Next research steps
1. Validate Snapshot X plugin ABI/lifecycle against the adapter model above.
2. Define minimal adapter contract/API boundary (input schema, resolution callback, failure modes).
3. Produce architecture options matrix:
   - thin execution-gate wrapper
   - full custom strategy
   - validator+executor split
4. Map each option to FAO/Townhall adoption constraints (upgradeability, audit scope, operational ownership).
