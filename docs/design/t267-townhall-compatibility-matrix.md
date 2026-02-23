# T267 — Compatibility matrix: native Townhall vs Futarchy layer

Date: 2026-02-16 (UTC)

## Objective
Define clear ownership boundaries so Townhall MVP work can reuse Snapshot Townhall patterns without architectural drift.

## Boundary model
- **Native Townhall (upstream-aligned):** generic proposal UX, activity feed, deterministic API contracts, reusable UI primitives.
- **Futarchy layer (custom):** bond semantics, market-mode upgrades, evaluator/CTF/SX arbitration linkage, futarchy-specific state transitions.
- **Bridge points (controlled adapters):** where native UI/API calls are translated into futarchy-aware behavior.

## Compatibility matrix
| Surface | Native Townhall ownership | Futarchy ownership | Current status | Rule |
|---|---|---|---|---|
| Routes/UI shell (`/proposals`, `/bonds`, `/activity`) | ✅ | ➖ | Implemented | Keep route structure and lightweight primitives upstream-compatible. |
| Proposal CRUD schema/UI | ✅ | ➖ | Implemented | Proposal core fields stay generic; futarchy metadata must be additive. |
| Proposal lifecycle (draft/active/closed) | ✅ | ➖ | Implemented | Core lifecycle remains generic and independent from bond/evaluator outcomes. |
| Activity timeline and source attribution | ✅ | ✅ | Implemented base, attribution split ongoing | Event format stays generic; futarchy adds extra typed metadata only. |
| Bond placement + totals/ledger | ➖ | ✅ | Implemented | Bond logic is futarchy-owned; do not leak into generic proposal status semantics. |
| Deterministic action endpoints | ✅ | ✅ | Implemented | Keep stable contracts; futarchy-specific actions use explicit names/payloads. |
| `marketMode` / futarchy-ready upgrade | ➖ | ✅ | Planned (T269/T270) | Introduce as explicit opt-in extension, never implicit default. |
| CTF/evaluator/SX execution adapters | ➖ | ✅ | Planned | Must be isolated behind adapter interfaces and feature flags. |
| Snapshot Townhall component reuse | ✅ | ✅ | In progress | Reuse presentational components first; isolate futarchy state machine in local modules. |

## Drift-prevention rules
1. **No semantic overloading:** proposal approval/execution semantics must not be inferred from bond winner.
2. **Additive extension only:** futarchy fields/actions are additive and namespaced, not replacements of core primitives.
3. **Adapter boundary required:** any chain/evaluator integration goes through explicit adapter interfaces.
4. **Deterministic contract first:** API payload/output contracts stay stable before UX polish.
5. **Source attribution preserved:** all mutating actions must keep actor/source traceability.

## Review checklist (for future changes)
- [ ] Does this change alter generic proposal lifecycle semantics?
- [ ] Are futarchy-specific fields clearly additive and named explicitly?
- [ ] Is chain/evaluator logic isolated behind adapters?
- [ ] Does activity/audit output still preserve actor/source?
- [ ] Can upstream Townhall UI primitives be updated without touching futarchy core logic?

## Suggested next step
Use this matrix as the gate for docs-only commit task T286 and for futarchy hook tasks T269–T272.
