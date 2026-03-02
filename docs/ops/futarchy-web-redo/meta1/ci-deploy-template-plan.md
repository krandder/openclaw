# WEBREDO-M1-14 — CI/Deploy Pipeline Templates Plan

Date: 2026-03-02  
Task: T634  
Parent: T596 (META-1)

## Objective

Define shared CI and deployment templates for all Futarchy web surfaces so releases are:

- consistent across apps and shared packages,
- promotable across environments without rebuild drift,
- guarded by explicit approvals and quality gates,
- reversible with fast, rehearsed rollback,
- controllable during freeze windows.

In-scope release surfaces:

- `landing` (`futarchy.ai`)
- `townhall` (`townhall.futarchy.ai`)
- `markets` (`markets.futarchy.ai`)
- `fao` (`fao.futarchy.ai`)
- shared packages used by all apps (`contract-client`, `wallet-connector`, `data-access`, chart/utils, etc.)

---

## 1) Shared template architecture

Template families:

- `ci/base.yml`
  - bootstrap, cache, lint, typecheck, unit baseline, secret scan
- `ci/package.yml`
  - shared package test/build/publish candidate
- `ci/app.yml`
  - app test/build/sign/smoke candidate flow
- `deploy/environment.yml`
  - environment deploy (staging/prod), health and KPI gates
- `release/promotion.yml`
  - artifact promotion workflow + approvals + release notes/tagging
- `release/freeze-control.yml`
  - freeze on/off policy enforcement and exceptions

Parameter contract (all templates):

- `surface`: `landing|townhall|markets|fao|shared`
- `environment`: `ci|staging|prod`
- `riskClass`: `low|medium|high|critical`
- `requiresCanary`: boolean
- `criticalJourneySuite`: named smoke/e2e profile
- `kpiGateProfile`: threshold profile for canary/promotion

Execution mode:

- Pull Requests: affected-projects mode (changed surface + impacted shared packages)
- Protected branches (`main`, `release/*`): full matrix for all impacted surfaces
- Release tags: full release validation + artifact promotion gates

---

## 2) Per-app pipeline stages and required checks

## 2.1 Common stage model (apps)

All app pipelines share these ordered stages:

1. `setup`
2. `lint_typecheck`
3. `unit_component`
4. `integration_mocks`
5. `build`
6. `artifact_sign_sbom`
7. `smoke_critical_journeys`
8. `deploy_staging`
9. `post_deploy_synthetic`
10. `promotion_gate`
11. `deploy_prod` (manual approval required)
12. `post_prod_verify`

Blocking required checks (every app):

- `check/lint-typecheck`
- `check/unit-component`
- `check/integration-mocks`
- `check/build`
- `check/artifact-integrity` (signature + provenance + SBOM)
- `check/security-vuln-gate` (policy severity threshold)
- `check/smoke-critical-journeys`
- `check/staging-synthetic`
- `check/promotion-gate`

## 2.2 App-specific required checks

**landing**

- route/deeplink integrity checks
- cross-surface status-card rendering checks
- basic SEO metadata regression check

**townhall**

- proposal lifecycle smoke (`create -> publish -> evaluate-state visibility`)
- role-gated action enforcement checks
- snapshot link and metadata consistency checks

**markets**

- quote/trade flow smoke (buy/sell/approval path)
- chart data integrity sanity check
- chain/rpc fallback smoke for read/write paths

**fao**

- buy/ragequit transaction journey smoke
- treasury and holdings freshness checks
- allowance/approval state-machine path check

## 2.3 Shared package pipeline

Stages:

1. `setup`
2. `lint_typecheck`
3. `unit`
4. `consumer_contract_tests` (mock consumers)
5. `api_semver_guard`
6. `build`
7. `publish_candidate`

Blocking checks:

- coverage threshold per package policy
- API/type surface diff check (semver compliance)
- dependency/security scan gate
- package signature/provenance checks

---

## 3) Artifact + versioning strategy

## 3.1 Immutable artifact contract

Every build artifact must contain:

- `artifactSha` (content-addressed immutable id)
- source `commitSha`
- `surface` or package name
- normalized `version`
- build metadata (timestamp, runner image, toolchain versions)
- SBOM and provenance attestation

No environment-specific rebuilds are allowed after CI candidate creation.

## 3.2 Versioning policy

- shared packages: strict semver (`major.minor.patch`)
- apps: release tag `surface@YYYY.MM.DD.N` (or semver if adopted later)
- release bundle manifest (`release-manifest.json`) pins:
  - app versions,
  - shared package versions,
  - runtime config schema version,
  - feature-flag snapshot id,
  - migration set id (if any)

## 3.3 Promotion model

Promotion path is always artifact-based:

`candidate -> staging -> production`

Promotion requires:

- successful staging verification
- all blocking checks green
- required approvals present
- no active freeze (unless approved exception)

---

## 4) Deployment and promotion controls

## 4.1 Staging deployment template

- trigger: merge to `main` or manual promotion from candidate
- deploy exact signed candidate artifact
- run synthetic probes + critical user journey smoke
- produce deploy report artifact with health/KPI summary

## 4.2 Production promotion template

- manual approval gate (required approvers below)
- canary-first rollout for `medium/high/critical` risk releases
- canary observation window with KPI/SLO checks
- auto-halt on gate failure
- full rollout only after canary passes

Required promotion approvers:

- engineering owner of affected surface
- release manager / ops owner
- security approver for security-sensitive or high-risk changes

## 4.3 Required gate inputs

- CI status checks (all blocking checks)
- vulnerability gate status
- staging synthetic status
- canary KPI profile status (error rate, latency, tx funnel regression)
- incident status (no open critical incident tied to release surface)

---

## 5) Rollback procedures

Rollback is mandatory artifact-based and rehearsed.

Rollback triggers:

- canary KPI/SLO breach
- critical path regression in post-deploy checks
- incident commander requests rollback
- security incident linked to active release

Rollback runbook (template-enforced sequence):

1. stop rollout / lock further promotions
2. redeploy previous known-good artifact from manifest history
3. revert config/flag snapshot to prior approved version
4. execute rollback synthetic checks
5. post rollback incident annotation + timeline capture

Schema safety policy:

- deploys must follow expand/contract migration strategy
- unsafe, non-reversible DB migrations are blocked from standard pipeline and require explicit exception workflow

Rollback SLO target:

- time-to-stable-previous-release <= 15 minutes for app-only rollback

---

## 6) Release freeze procedures

Freeze modes:

- **scheduled freeze**: pre-announced periods (launch windows, holidays, audits)
- **incident freeze**: immediate freeze during reliability/security incidents

Freeze behavior (enforced by `release/freeze-control.yml`):

- block all production promotion jobs by default
- allow only:
  - rollback deployments
  - approved hotfixes with `freeze-exception` label + linked incident/ticket

Freeze exception approvals:

- release manager + incident commander (for incident freeze)
- release manager + product owner (for scheduled freeze exception)

Unfreeze criteria:

- freeze window ended or incident resolved
- readiness checks rerun and green
- explicit unfreeze event logged with approver identities

---

## 7) Branch protection and required checks policy

Per-surface branch protection must require status checks before merge:

- all `check/*` blocking checks for impacted surfaces
- `check/security-vuln-gate`
- `check/artifact-integrity`
- `check/required-approvals` (for release branches)

Rules:

- no direct push to protected branches
- no bypass of required checks except audited emergency admin action
- force-push disabled on protected branches

---

## 8) Adoption sequence

1. Implement base + package templates and wire shared packages first.
2. Onboard `markets` and `townhall` (higher operational risk surfaces).
3. Onboard `fao` and `landing`.
4. Enable production canary and freeze-control workflows for all surfaces.
5. Remove legacy bespoke pipelines only after two successful full release cycles.

---

## 9) Acceptance mapping

This plan satisfies T634 acceptance:

- **Per-app pipeline stages + required checks**: defined shared stage model, blocking checks, and app-specific required checks for `landing`, `townhall`, `markets`, and `fao`.
- **Artifact/versioning strategy**: immutable signed artifacts, release manifest pinning, and promotion without rebuild.
- **Rollback + release freeze procedures**: explicit rollback triggers/runbook, rollback constraints/SLO, freeze modes, exception approvals, and unfreeze criteria.
