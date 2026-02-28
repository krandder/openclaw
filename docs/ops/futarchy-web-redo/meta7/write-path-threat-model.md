# T713 — Write-Path Threat Model (Proposal Creation, Trade, Resolution)

Date: 2026-02-28 UTC  
Task: T713  
Parent: T602 (META-7)  
Source: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## Objective

Produce a threat model for all critical write paths across target surfaces (Townhall proposal creation, Markets trade flow, resolution/finalization paths), with explicit threat matrix, severity/likelihood scoring, and prioritized mitigation backlog with accountable owners.

---

## 1) Scope and assumptions

In-scope write paths:
1. Proposal creation/update writes (Townhall)
2. Trade intent/submit/settlement writes (Markets)
3. Resolution/finalization writes (Townhall/Markets/FAO)

Scoring model:
- Severity (S): 1-5
- Likelihood (L): 1-5
- Risk score: S x L

Risk bands:
- 1-5 low
- 6-10 moderate
- 11-15 high
- 16-25 critical

---

## 2) Assets, actors, and trust boundaries

Critical assets:
- write authorization decisions
- signed transaction intent payloads
- proposal/market resolution state
- settlement and audit records
- session credentials and control-plane flags

Threat actors:
- external attacker
- malicious authenticated user
- compromised client/session
- compromised dependency/provider
- insider/operator misuse

Trust boundaries:
- client ↔ API gateway
- API ↔ authz/policy service
- backend ↔ chain/RPC/indexer data-plane
- ops tooling ↔ production control plane

---

## 3) Threat matrix by asset/actor/vector

| ID | Asset | Actor | Vector | Affected write path | Impact |
|---|---|---|---|---|---|
| T1 | Authorization integrity | Authenticated malicious user | Privilege escalation / missing role checks | Proposal create/update | Unauthorized governance writes |
| T2 | Proposal content integrity | External attacker | Injection in proposal payload | Proposal create/update | Stored malicious content |
| T3 | State-transition correctness | Insider/operator | Manual override misuse | Proposal resolution | Invalid lifecycle transitions |
| T4 | Transaction intent integrity | Compromised client | Quote/submit tampering | Trade write path | User signs unintended trade |
| T5 | Replay protection | External attacker | Nonce replay / duplicate submit | Trade write path | Duplicate or conflicting writes |
| T6 | Quote correctness | Compromised dependency | Stale/manipulated data feed | Trade write path | Mispriced execution risk |
| T7 | Write safety controls | Malicious user | Direct API bypass of UI gates | Trade/resolution writes | Unsafe writes during degraded state |
| T8 | Final outcome integrity | Insider/attacker | Unauthorized resolution write | Resolution path | Incorrect settlement outcome |
| T9 | Data consistency | Dependency failure | Chain/indexer divergence accepted | Resolution path | Wrong finalization state |
| T10 | Auditability | Operator error | Missing immutable write trail | All write paths | Non-repudiation/compliance gaps |
| T11 | Session credentials | External attacker | Token theft/fixation | All write paths | Unauthorized writes |
| T12 | Control-plane safety | Insider/attacker | Kill-switch/config misuse | All write paths | Unsafe re-enable or broad outage |

---

## 4) Severity + likelihood scoring

| ID | Severity | Likelihood | Score | Band | Notes |
|---|---:|---:|---:|---|---|
| T1 | 4 | 3 | 12 | High | AuthZ flaws directly impact write legitimacy |
| T2 | 3 | 3 | 9 | Moderate | Injection risk moderate with sanitization gaps |
| T3 | 4 | 2 | 8 | Moderate | Less frequent, high governance impact |
| T4 | 5 | 3 | 15 | High | Trade intent tampering impacts user funds |
| T5 | 4 | 3 | 12 | High | Replay/nonce races plausible in multi-provider paths |
| T6 | 5 | 4 | 20 | Critical | Data manipulation can cause systemic financial harm |
| T7 | 5 | 3 | 15 | High | Server-side gate bypass can violate safety state |
| T8 | 5 | 2 | 10 | Moderate | Severe impact, lower likelihood with controls |
| T9 | 5 | 3 | 15 | High | Divergence is plausible during incidents |
| T10 | 3 | 3 | 9 | Moderate | Audit gaps hinder response and trust |
| T11 | 5 | 3 | 15 | High | Session compromise remains high-impact |
| T12 | 4 | 2 | 8 | Moderate | Control-plane misuse can amplify incidents |

Critical/high-priority risks (score >= 15): T6, T4, T7, T9, T11.

---

## 5) Mitigation backlog with owners

| Backlog ID | Threats | Mitigation | Owner | Priority |
|---|---|---|---|---|
| M1 | T1, T7, T8 | Centralized deny-by-default server-side authz policy for all write endpoints + policy tests | Backend Lead | P0 |
| M2 | T4 | Signed-intent binding (quote hash, slippage, expiry, target) verified before submit | Markets Eng Lead | P0 |
| M3 | T5 | Idempotency + nonce/replay guard service and duplicate-submit suppression | Platform Eng | P0 |
| M4 | T6, T9 | Multi-source consistency checks with stale/inconsistent hard-stop for writes | Data Platform Lead | P0 |
| M5 | T11 | Session hardening: short-lived tokens, risk-based re-auth, session anomaly detection | Security Owner | P0 |
| M6 | T2 | Strict input sanitization + output encoding for proposal/trust-rich text fields | AppSec Owner | P1 |
| M7 | T3, T12 | Dual-control for manual overrides/kill-switch actions with reason+expiry | SRE Lead | P1 |
| M8 | T10 | Immutable write-audit trail (actor, before/after, correlation id, evidence link) | Observability Owner | P1 |
| M9 | T9 | Automated divergence detector + quarantine mode for suspect data domains | Data Platform Lead | P1 |
| M10 | T1-T12 | Quarterly threat-model review and adversarial tabletop drills | Security Owner + Product | P2 |

Backlog governance:
- every item requires owner, ticket, due date,
- unresolved P0 items block broad rollout without approved waiver,
- waivers need explicit risk acceptance and expiry.

---

## 6) Verification and governance

Verification requirements:
1. control-specific unit/integration tests
2. negative/bypass tests on critical write endpoints
3. observability alerts proving detection coverage
4. runbook update for changed mitigation behavior

Review cadence:
- weekly review of open P0/P1 risk items,
- pre-release check: no unresolved critical risks without waiver,
- mandatory threat-model update after material security incidents.

---

## 7) Acceptance mapping (T713)

- **Threat matrix by asset/actor/vector**
  - Covered in section 3

- **Severity + likelihood scoring**
  - Covered in section 4

- **Mitigation backlog with owners**
  - Covered in section 5
