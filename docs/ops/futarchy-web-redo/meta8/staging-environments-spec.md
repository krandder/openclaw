# WEBREDO-M8-03 — Staging environments spec (futarchy/townhall/fao/markets)

Date: 2026-03-03  
Task: T725  
Parent: T603 (META-8)  
Status: Execution-ready

## Objective

Define staging environment architecture per subdomain surface that preserves isolation, enables deterministic validation, and controls promotion to release.

---

## 1) Scope

In scope:
- environment topology and isolation boundaries,
- data seeding and reset policy,
- access controls and release promotion gates.

Out of scope:
- production runtime topology changes,
- non-staging local developer sandbox conventions.

---

## 2) Env topology + isolation boundaries (required)

### 2.1 Surface-specific staging topology

Staging must provide explicit per-surface deployments:
- `staging.futarchy.<domain>` (aggregator/root shell),
- `staging.townhall.<domain>`,
- `staging.fao.<domain>`,
- `staging.markets.<domain>`.

Each surface gets independent deployment unit, health checks, and rollback pointer.

### 2.2 Shared vs isolated components

Allowed shared components (explicitly governed):
- identity/auth integration layer,
- observability stack,
- staging ingress and TLS automation.

Isolated per surface by default:
- frontend artifact/version,
- API service instance where feasible,
- cache namespace,
- feature-flag namespace.

### 2.3 Network and data isolation boundaries

Isolation boundaries must include:
- per-surface service identity and credentials,
- segmented data stores or schema namespaces,
- separate message/topic namespaces,
- strict egress allowlists for staging-only dependencies.

Cross-surface data reads must use explicit contracts; no implicit shared mutable state.

### 2.4 Environment tiers

Recommended staging tiers:
- `stg-shared` (integration baseline),
- `stg-preprod` (release-candidate fidelity),
- optional `stg-canary` (promotion verification).

Promotion between tiers requires artifact immutability and signed version metadata.

### 2.5 Configuration and secret partitioning

Requirements:
- no production secrets in staging,
- per-tier/per-surface secret scopes,
- immutable config snapshots attached to each deployment,
- configuration drift detection between intended and active state.

---

## 3) Data seeding and reset policy (required)

### 3.1 Seed dataset classes

Seed data must include:
- baseline reference entities (proposals/markets/users as synthetic fixtures),
- cross-app linkage fixtures for Townhall/FAO/Markets,
- deterministic transaction history fixtures,
- negative-path fixtures (invalid states, stale data, failed tx states).

### 3.2 Deterministic seeding rules

Seeding must be reproducible:
- fixed seed version id,
- ordered migration + seed execution,
- deterministic IDs/timestamps where feasible,
- seed manifest with checksums and counts.

Same seed version + code version must produce same baseline state.

### 3.3 Reset policy

Reset modes:
- scheduled full reset window (e.g., daily/weekly for shared staging),
- on-demand reset for incident recovery,
- scoped reset per surface/namespace for rapid iteration.

Every reset must emit an audit event with actor, timestamp, and reason.

### 3.4 Data freshness and synthetic/real boundary

Policy:
- staging uses synthetic or sanitized data only,
- no direct production PII copy,
- freshness SLA for seed refresh (documented cadence),
- stale-seed detection alerts when threshold exceeded.

### 3.5 Post-seed verification

After seed/reset, run deterministic checks:
- entity count/hash assertions,
- cross-app linkage integrity checks,
- smoke transaction simulations,
- dashboard status green before environment marked ready.

---

## 4) Access controls and release promotion gates (required)

### 4.1 Access control model

Access must be role-based:
- viewer (read-only),
- tester (run suites, trigger non-destructive ops),
- operator (deploy/reset with approval),
- admin (policy and emergency controls).

All privileged actions require authenticated identity and audit logging.

### 4.2 Subdomain access restrictions

Per-surface controls:
- optional IP/CIDR allowlisting for sensitive staging tiers,
- SSO enforcement for internal tiers,
- explicit partner/testing exceptions with expiry.

No anonymous access on sensitive preprod tiers.

### 4.3 Promotion gate requirements

Promotion (staging -> release candidate -> production) requires:
- cross-app E2E suite pass on target artifact,
- security checks and policy compliance pass,
- no unresolved critical incidents for candidate,
- signed release approval from required reviewers.

Fail-closed promotion rule:
- if required gate evidence bundle is missing/unreadable or artifact digest cannot be verified, promotion must be blocked (no manual "assume pass" override without explicit incident waiver).

### 4.4 Gate artifact contract

Each promotion decision must reference:
- artifact digest/version,
- test evidence bundle IDs,
- config snapshot ID,
- approver identities and timestamps,
- rollback plan id.

### 4.5 Rollback and freeze controls

Controls:
- immediate rollback to last known-good artifact per surface,
- freeze switch to halt promotions during incident,
- post-rollback verification checks mandatory before unfreeze.

---

## 5) Observability and governance

Required signals:
- per-surface deploy status and drift,
- seed/reset event stream,
- access/audit logs for privileged actions,
- promotion gate outcomes and failure reasons.

Governance cadence:
- periodic review of staging topology and access roster,
- seed quality review and fixture deprecation policy,
- incident-driven updates to gating criteria.

---

## 6) QA checklist

Must verify:
- topology defines explicit surface boundaries and shared-component constraints,
- seeding/reset produces deterministic, auditable environment state,
- access controls enforce least privilege,
- promotion gates block unsafe releases and preserve rollback readiness.

---

## 7) Acceptance mapping

This spec satisfies T725 acceptance by defining:

- **Env topology + isolation boundaries**: per-subdomain topology, shared/isolated component rules, network/data boundaries, tiering, and config/secret partitioning.
- **Data seeding and reset policy**: deterministic seed classes/rules, reset modes, synthetic-data policy, and post-seed verification.
- **Access controls and release promotion gates**: RBAC model, subdomain restrictions, promotion prerequisites, gate artifact contract, and rollback/freeze controls.
