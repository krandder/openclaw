# T714 — Signer Permissions + Role-Gate Validation Spec

Date: 2026-02-28 UTC  
Task: T714  
Parent: T602 (META-7)

## Objective

Define a signer permission model and role-gate validation framework for all critical action paths, enforcing least-privilege access and deterministic escalation for role/signer mismatches.

---

## 1) Scope and security principles

In scope action paths:
- Townhall: proposal create/update/state-transition actions,
- Markets: quote-confirm-submit trade path,
- Resolution: market/proposal resolution and settlement-affecting writes,
- Control-plane safety actions: emergency gating, kill-switch toggles.

Security principles:
1. deny-by-default for all write actions,
2. explicit action -> role -> signer mapping,
3. signer identity must match authorized role context,
4. least-privilege and time-bounded elevation,
5. auditable decision and escalation trail.

---

## 2) Action -> role -> signer mapping

## 2.1 Canonical roles

- `viewer` (read-only)
- `operator` (routine operational actions)
- `proposer` (proposal drafting/submission scope)
- `trader` (trade execution scope)
- `resolver` (resolution/finality actions)
- `security_admin` (control-plane and emergency actions)
- `incident_commander` (temporary elevated emergency authority)

## 2.2 Signer classes

- `wallet_signer` (end-user wallet for user-authorized writes)
- `service_signer` (service key for backend-managed actions)
- `multisig_signer` (high-risk actions requiring multi-party approval)
- `break_glass_signer` (time-limited emergency signer with strict controls)

## 2.3 Mapping matrix

| Action path | Required role(s) | Allowed signer class | Additional controls |
|---|---|---|---|
| Proposal draft/create | proposer | wallet_signer | session freshness + anti-replay |
| Proposal metadata edit (own scope) | proposer | wallet_signer | ownership check + edit window rule |
| Proposal state transition (admin path) | operator or resolver | service_signer or multisig_signer | dual-approval for non-routine transitions |
| Trade submit | trader | wallet_signer | signed-intent binding + risk checks |
| Trade cancel/replace (if supported) | trader | wallet_signer | ownership + nonce checks |
| Resolution finalization | resolver | multisig_signer (preferred) or service_signer with dual-control | strict policy gates + immutable audit |
| Settlement parameter override | security_admin | multisig_signer | mandatory approval quorum |
| Kill-switch enable/disable | security_admin | multisig_signer or break_glass_signer | two-person rule + expiry |
| Emergency read-only mode | incident_commander + security_admin | break_glass_signer | incident ID + forced expiry + post-review |

Rules:
- any unmapped action is blocked,
- signer class mismatch is hard-fail,
- high-risk actions (resolution/control-plane) should prefer multisig.

---

## 3) Least-privilege policy

## 3.1 Policy requirements

- roles grant minimum action scope required for function,
- no role should include unrelated action families by default,
- production write roles are separated from read/observability roles,
- privileged roles require stronger auth controls and shorter session windows.

## 3.2 Scope boundaries

Least-privilege dimensions:
- action scope (which actions)
- resource scope (which proposal/market/chain)
- environment scope (prod/staging)
- time scope (validity duration)

Examples:
- proposer role may create/edit proposals but cannot finalize resolution,
- trader role may execute own trades but cannot alter settlement state,
- operator role can run routine maintenance but cannot bypass multisig for critical controls.

## 3.3 Elevation policy

Temporary elevation allowed only when:
- ticket/incident reference exists,
- explicit approver recorded,
- expiry is defined (auto-expire required),
- post-use review is mandatory.

Persistent elevation without expiry is prohibited.

---

## 4) Role-gate validation pipeline

Validation sequence for every write action:
1. authenticate principal and signer identity,
2. resolve effective role set,
3. validate action mapping exists,
4. validate signer class allowed for mapped action,
5. validate resource/environment/time constraints,
6. validate additional controls (quorum, ownership, risk checks),
7. emit immutable authz decision event.

Failure handling:
- fail closed,
- return policy-safe error,
- log reason code (no secret leakage),
- increment security telemetry counters.

---

## 5) Escalation for role/signer mismatches

## 5.1 Mismatch categories

- **R1:** role missing for attempted action
- **R2:** signer class not allowed for action
- **R3:** signer identity mismatch with claimed principal
- **R4:** elevated role used outside approved scope/expiry
- **R5:** repeated denied attempts suggest abuse/misconfiguration

## 5.2 Escalation policy

- R1/R2 single event: warning-level log + user-safe rejection
- R3 or repeated R1/R2 (>3 in 10 min): high-priority security alert
- R4: immediate high/critical alert + revoke elevation token
- R5 sustained pattern: incident creation + temporary protective controls (rate limit/lock)

## 5.3 Ownership routing

- Backend/platform owner: policy mapping defects
- Security owner: suspicious mismatch patterns and credential concerns
- Domain owner (Townhall/Markets/Resolution): business logic ownership checks
- Incident commander: Sev-1/Sev-2 mismatch impact cases

## 5.4 Response actions

- block write path for offending principal/session,
- force re-auth/signature refresh when integrity uncertain,
- rotate/revoke compromised signer credentials if indicated,
- annotate incident timeline with mismatch evidence.

---

## 6) Audit, telemetry, and governance

Required audit fields per decision:
- timestamp,
- action,
- principal id,
- effective role,
- signer class + signer id hash,
- allow/deny outcome,
- reason code,
- linked ticket/incident (if elevated).

Telemetry:
- deny rate by action and mismatch category,
- signer mismatch trend by environment,
- elevation usage and expiry compliance,
- high-risk action approval quorum compliance.

Governance checks:
- quarterly role review and entitlement recertification,
- monthly mismatch trend review,
- mandatory policy diff review before release.

---

## 7) QA checklist

1. verify all write actions map to explicit role/signer policy entries
2. verify deny-by-default for unmapped actions
3. verify signer-class mismatch hard-fail behavior
4. verify least-privilege boundaries via negative tests
5. verify elevation expiry and auto-revocation behavior
6. verify escalation triggers and routing for mismatch categories
7. verify audit and telemetry fields for allow/deny decisions

---

## 8) Acceptance mapping (T714)

- **Action -> role -> signer mapping**
  - Covered in section 2

- **Least-privilege policy**
  - Covered in section 3

- **Escalation for role/signer mismatches**
  - Covered in section 5
