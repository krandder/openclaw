# WEBREDO-M1-14 — CI + Deploy Pipeline Template Plan

Date: 2026-03-02  
Task: T634  
Parent: T596 (META-1)

## Objective

Define reusable CI and deployment template contracts for all Futarchy web apps so release operations are consistent, auditable, promotable, and reversible.

In scope:
- `apps/landing`
- `apps/townhall`
- `apps/fao`
- `apps/markets`
- shared packages consumed by those apps (`contract-client`, `wallet`, `data`, design/chart utilities)

This plan is implementation-oriented but CI-vendor agnostic (usable with GitHub Actions/GitLab/CircleCI wrappers).

---

## 1) Shared template family

Template files (single source of truth):
- `ci/templates/ci-pr.yml`
- `ci/templates/ci-main.yml`
- `ci/templates/deploy-promote.yml`
- `ci/templates/deploy-rollback.yml`
- `ci/templates/freeze-control.yml`

Per-app wrapper files:
- `ci/apps/landing.yml`
- `ci/apps/townhall.yml`
- `ci/apps/fao.yml`
- `ci/apps/markets.yml`

Each wrapper must provide:
- `app_id`, `app_path`
- `build_command`, `test_command`, `package_command`
- `required_checks[]`
- `critical_journey_suite`
- `kpi_profile` (error/latency/tx success budgets)
- `approval_policy` (`single` or `two_person`)

Template outputs (standardized for all apps):
- `release_id`
- `artifact_digest`
- `sbom_url`
- `checks_manifest_url`
- `promotion_decision` (`approved|rejected|auto_halt`)
- `rollback_candidate_release_id`

Non-negotiable invariant:
- **Build once, promote many**: never rebuild between staging and production.

---

## 2) Per-app pipeline stages and required checks

All app pipelines use the same stage IDs and ordering.

### Stage model (mandatory)

1. `setup`
2. `static_quality`
3. `test`
4. `security_supply_chain`
5. `build`
6. `artifact_sign_publish`
7. `deploy_target`
8. `post_deploy_validation`
9. `promotion_gate`
10. `progressive_rollout`
11. `production_verification`

### Global blocking checks

Every app must publish and pass these gate types:
- lint/type/format checks
- unit + integration checks
- security + dependency policy checks
- artifact integrity (signature/provenance/SBOM)
- post-deploy smoke/synthetic checks
- promotion-gate approval checks

If any required check is missing, template fails hard (no silent pass).

### App-specific required check IDs

`apps/landing`
- `landing.static.lint-type-format`
- `landing.test.unit-component`
- `landing.route.link-integrity`
- `landing.seo.schema-validation`
- `landing.analytics.funnel-smoke`
- `landing.security.supply-chain`
- `landing.deploy.smoke-core-routes`

`apps/townhall`
- `townhall.static.lint-type-format`
- `townhall.test.lifecycle-fixtures`
- `townhall.tx.simulation-preflight`
- `townhall.auth.role-gated-routes`
- `townhall.snapshot.link-verification`
- `townhall.security.supply-chain`
- `townhall.deploy.lifecycle-smoke`

`apps/fao`
- `fao.static.lint-type-format`
- `fao.test.tx-state-machine-smoke`
- `fao.data.freshness-timestamp-check`
- `fao.quote.guardrail-check`
- `fao.status.dependency-panel-check`
- `fao.security.supply-chain`
- `fao.deploy.quote-exec-synthetic`

`apps/markets`
- `markets.static.lint-type-format`
- `markets.test.quote-determinism-fixtures`
- `markets.chart.correctness-smoke`
- `markets.approvals.state-machine-check`
- `markets.chain.failover-path-check`
- `markets.reconciliation.post-trade-smoke`
- `markets.security.supply-chain`
- `markets.deploy.trading-path-synthetic`

Shared package blocking checks:
- `pkg.contract-client.abi-compat`
- `pkg.tx-engine.transition-coverage`
- `pkg.data-adapters.fallback-stale-detection`
- `pkg.design-system.critical-primitive-snapshots`

---

## 3) Artifact and versioning strategy

### Immutable artifact contract

`ci-main.yml` emits one immutable bundle per app commit containing:
- app build output
- `build-metadata.json` (`commit_sha`, `tree_hash`, UTC build time, builder id)
- `sbom.json`
- `checks-manifest.json`
- provenance attestation + signature

### Versioning policy

- Release candidate format: `<app>@<semver>+<shortsha>`
- Optional prerelease suffixes: `-rc.N`, `-canary.N`
- Production release requires signed provenance and immutable `release_id`
- Hotfix releases must include incident/ticket reference

### Promotion rules

- Exactly one artifact per app commit (per release candidate)
- Staging and production must use the same `release_id` + digest
- Mutable tags (e.g., `latest`) are rejected in production
- Runtime config remains externalized and versioned separately
- Release ledger records: release IDs, digests, approvals, verification outcomes

### Retention rules

- Keep at least last 20 production artifacts per app
- Keep at least 30 days of staging artifacts
- Never delete active rollback candidates

---

## 4) Promotion controls

Production promotion (`staging -> production`) requires all:
- all required checks green
- staging smoke/synthetic suite green
- canary KPI policy green
- explicit approval per app policy
- no active freeze (unless break-glass exception approved)

Default canary profile:
- 5% for 10 minutes
- 25% for 15 minutes
- 100% only after thresholds remain green

Auto-halt conditions:
- error rate threshold breach
- latency threshold breach
- tx success threshold breach
- critical synthetic failure

Approval policy by app:
- `landing`: single approval (release owner)
- `townhall`: two-person (release owner + ops/on-call)
- `fao`: two-person (release owner + ops/on-call)
- `markets`: two-person (release owner + ops/on-call)

---

## 5) Rollback procedure (template-defined)

Rollback triggers (any one):
- sustained SLO error-rate breach
- tx success regression beyond policy for >=10 minutes
- critical route unavailable >5 minutes
- deterministic synthetic mismatch
- confirmed security issue in deployed artifact

`deploy-rollback.yml` flow:
1. Resolve last-known-good `release_id` from release ledger (or explicit input)
2. Redeploy prior immutable artifact (no rebuild)
3. Run post-rollback smoke/synthetic checks
4. Record incident id, reason, actor, and target release in ledger
5. Notify release/on-call channels

Rollback targets:
- decision-to-trigger <=10 minutes
- stabilize <=20 minutes from trigger

Guardrail:
- if release behavior is uncertain, rollback first; evaluate roll-forward after stability.

---

## 6) Release freeze procedure

Freeze scopes:
- `global_freeze` (blocks all production promotions)
- `app_freeze:<app_id>` (blocks one app)

### Activation criteria

Enable freeze when any apply:
- unresolved production incident with unknown root cause
- critical dependency/security advisory
- major governance/market event requiring release stability
- 2+ failed production deployments in 24h

### Freeze workflow (`freeze-control.yml`)

1. Set freeze scope and reason
2. Persist actor, timestamps, and approval notes
3. Promotion gates deny production deploys immediately
4. Emit audit event and notify release channel

### Break-glass exception

Allowed only for:
- security remediation
- service restoration

Requires:
- two-person approval (release owner + incident commander/on-call)
- exception reason attached to release metadata
- post-release review note

### Lift criteria

Freeze can be removed only when:
- root cause is documented
- mitigation validated in staging
- release owner + on-call approve lift
- freeze flag is cleared via `freeze-control.yml`

---

## 7) Template behavior contract

`ci-pr.yml`
- runs stages 1-4 for affected app/package scope
- publishes required check IDs as branch-protection-compatible statuses

`ci-main.yml`
- reruns quality/security gates and stages 5-6
- publishes immutable artifact and writes `candidate` release ledger entry

`deploy-promote.yml`
- runs stages 7-11 for supplied `release_id`
- enforces freeze + approval policies and records promotion decision

`deploy-rollback.yml`
- resolves rollback target and redeploys immutable artifact
- writes rollback audit event with incident metadata

`freeze-control.yml`
- sets/clears freeze state for `global` or per-app scope
- provides auditable state consumed by promotion gates

---

## 8) Acceptance mapping (T634)

- **Per-app pipeline stages and required checks**
  - Defined in sections 2 and 7, including app-specific required check IDs and shared stage model.

- **Artifact/versioning strategy**
  - Defined in section 3 with immutable artifacts, version contract, promotion invariants, and retention.

- **Rollback and release freeze procedures**
  - Defined in sections 5 and 6 with triggers, workflows, controls, and exception handling.

This document is the implementation template contract for WEBREDO-M1-14.