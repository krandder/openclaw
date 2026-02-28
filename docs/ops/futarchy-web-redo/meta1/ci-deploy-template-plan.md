# WEBREDO-M1-14 — CI/Deploy Pipeline Templates Plan

Date: 2026-02-26  
Task: T634  
Parent: T596 (META-1)

## Objective

Design shared CI templates and deployment pipeline templates for multi-app Futarchy release management with:

- per-app quality gates,
- consistent artifact/version semantics,
- controlled promotion and rollback,
- explicit release freeze procedures.

Apps in scope:
- `landing` (`futarchy.ai`)
- `townhall`
- `markets`
- `fao`
- shared packages (`wallet-connector`, `contract-client`, `data-access`, etc.)

---

## 1) Pipeline template architecture

Template families:

- `ci-template.base`
  - lint, typecheck, unit tests, security checks
- `ci-template.package`
  - shared package-specific test matrix and publish checks
- `ci-template.app`
  - app build, component/integration tests, smoke E2E
- `deploy-template.environment`
  - deploy to `staging` / `prod` with approvals and rollout gates
- `release-template.promotion`
  - artifact promotion + changelog + release notes + tag creation

Execution model:
- monorepo/workspace aware “affected projects” detection for PRs
- full matrix runs on protected branches and release candidates

---

## 2) Per-app pipeline stages and required checks

## 2.1 Shared package pipeline (required)

Stages:
1. `setup` (deps/cache)
2. `lint + typecheck` (blocking)
3. `unit` (blocking)
4. `contract-mock integration` (blocking where applicable)
5. `schema/compat checks` (blocking)
6. `package build` (blocking)
7. `publish candidate artifact` (non-prod registry)

Required checks:
- coverage thresholds from T633 policy
- API/type surface diff check for semver compliance
- dependency vulnerability scan (severity gate)

## 2.2 App pipeline (landing/townhall/markets/fao)

Stages:
1. `setup`
2. `lint + typecheck` (blocking)
3. `unit + component tests` (blocking)
4. `integration mock tests` (blocking)
5. `build` (blocking)
6. `artifact signing + SBOM generation` (blocking)
7. `smoke e2e critical paths` (blocking)
8. `staging deploy` (manual approval optional per branch)
9. `post-deploy synthetic checks` (blocking for promotion)
10. `prod promotion gate` (manual approval + KPI gate)

Required app-specific checks:

- **markets**: tx funnel smoke, chart stability check, chain-aware wallet flow checks
- **townhall**: proposal lifecycle route checks, metadata load consistency, role-gated action checks
- **fao**: buy/ragequit flow smoke, treasury panel data freshness check
- **landing**: route/deeplink integrity checks, status card rendering checks

---

## 3) Artifact and versioning strategy

## 3.1 Artifact model

Each build artifact includes:
- immutable artifact ID (`artifactSha`)
- source commit SHA
- app/package name + version
- build metadata (time, builder, toolchain)
- SBOM + provenance attestation

## 3.2 Versioning policy

- shared packages: semver (`major.minor.patch`)
- app releases: calendar or semver release tag (`app@YYYY.MM.DD.N` or semver)
- release manifest maps app versions to package versions and contract/flag/config schema versions

## 3.3 Promotion model

- deploy uses artifact promotion, not rebuild per environment
- promotion path: `ci candidate -> staging -> prod`
- prod promotion requires:
  - signed artifact
  - staging validation pass
  - manual approval + gate checks

---

## 4) Environment deployment templates

## 4.1 Staging deploy

- automatic on main branch merge (or manual trigger)
- runs migration checks where needed
- executes synthetic tests + telemetry smoke
- marks release candidate status

## 4.2 Production deploy

- manual promotion only
- canary strategy by surface (percent traffic or shard)
- staged gates:
  1. preflight config/schema check
  2. canary deploy
  3. canary KPI observation window
  4. full rollout

## 4.3 Post-deploy verification

- health endpoints green
- key KPI dashboards under thresholds
- error-rate and latency guardrails
- tx funnel and wallet connect baseline checks (for markets/fao/townhall)

---

## 5) Rollback procedures

Rollback triggers:
- gate KPI breach during canary
- severe regression in critical journey tests
- elevated incident severity tied to current release

Rollback actions:
1. halt promotion / freeze rollout
2. switch traffic to previous stable artifact
3. re-pin shared package versions via release manifest rollback
4. run post-rollback synthetic checks
5. open incident + release postmortem ticket

Rollback constraints:
- rollback must be artifact-based (no hot rebuild)
- database/schema backward compatibility strategy required (expand/contract migrations)

---

## 6) Release freeze procedures

Freeze types:

- **scheduled freeze** (pre-announced)
- **incident freeze** (triggered by reliability/security event)

Freeze controls:
- block prod promotion jobs
- require explicit override approval from release owner + incident commander (if incident freeze)
- only allow:
  - rollback deploys
  - approved hotfixes tagged `freeze-exception`

Unfreeze criteria:
- incident mitigated or freeze window ended
- release readiness checklist re-run and passed

---

## 7) Promotion controls and approvals

Required approvals for prod promotion:
- engineering owner
- product/ops approver for user-facing high-risk changes
- security approver for security-sensitive changes

Gate inputs:
- test suite status
- vulnerability scan status
- config schema validation status
- canary KPI status
- open critical incidents count

---

## 8) CI reliability and anti-flake integration

- integrate T633 anti-flake policy:
  - deterministic test environments
  - flaky test quarantine lane
  - blocking lane excludes quarantined tests but enforces expiry policy
- pipeline metrics tracked:
  - mean build time
  - flaky rerun frequency
  - false-fail rate

---

## 9) Security and compliance controls in pipeline

Mandatory checks:
- secret scanning on PR and release branches
- dependency vulnerability scanning with severity gates
- signed artifact + provenance verification before deploy
- config validation with secret/public boundary checks

Optional but recommended:
- IaC checks for deploy templates
- policy-as-code enforcement for approval workflows

---

## 10) Template parameterization model

Template inputs:
- `surface`
- `environment`
- `riskClass`
- `requiresCanary` (bool)
- `criticalJourneySuite`
- `kpiGateProfile`

This allows one shared template family with controlled per-app overrides.

---

## 11) Adoption plan

Phase 1:
- implement base CI templates + shared package template
- onboard one canary app (`markets`) and one shared package

Phase 2:
- onboard `townhall`, `fao`, `landing`
- enforce artifact promotion and rollback templates

Phase 3:
- add freeze automation hooks and full KPI-gated promotions
- remove legacy bespoke pipelines

---

## 12) Acceptance mapping

This plan satisfies T634 acceptance by defining:

- **Per-app pipeline stages + required checks**: explicit stage model and app-specific gating checks.
- **Artifact/versioning strategy**: immutable signed artifacts, release manifest mapping, promotion without rebuild.
- **Rollback + release freeze procedures**: trigger criteria, artifact rollback flow, freeze controls, and unfreeze conditions.
