# T709 — Data Versioning + Schema Migration Policy

Date: 2026-02-27 UTC  
Task: T709  
Parent: T601 (META-6)

## Objective

Define a durable versioning and schema migration policy for data-plane contracts so producers and consumers can evolve safely, with explicit compatibility windows, controlled rollout strategy, and governed deprecation communication.

---

## 1) Scope and principles

In scope:
- data-plane schemas used across landing, Townhall, FAO, Markets, and shared services,
- producer/consumer contract evolution,
- migration rollout controls,
- deprecation lifecycle and communication.

Principles:
1. backward compatibility by default,
2. explicit versioning and compatibility windows,
3. staged migration with observability gates,
4. no silent breaking changes,
5. deprecation must be announced, measured, and enforced.

---

## 2) Schema evolution rules and compatibility windows

## 2.1 Versioning model

Use semantic schema versioning:
- `MAJOR.MINOR.PATCH`

Rules:
- **PATCH**: non-semantic fixes (descriptions/metadata) with no shape/meaning impact.
- **MINOR**: backward-compatible additive changes.
- **MAJOR**: breaking changes (field removal/rename/type narrowing/semantic redefinition).

Each schema must expose:
- `schemaName`
- `schemaVersion`
- `compatibilityLevel` (`backward|forward|full|none`)
- `effectiveFrom`

## 2.2 Allowed change matrix

Allowed in MINOR:
- add optional fields,
- add enum values only when consumers are tolerant,
- widen constraints if semantics preserved,
- add new message types with clear default ignore behavior.

Requires MAJOR:
- remove or rename existing fields,
- change field type incompatibly,
- tighten constraints that can reject previously valid payloads,
- alter required semantics of existing fields.

Disallowed without migration plan:
- repurposing field meaning without version bump,
- changing units/currency/precision semantics in place,
- hidden default changes that alter downstream behavior.

## 2.3 Compatibility windows

Default windows:
- MAJOR-to-MAJOR overlap window: **90 days** minimum
- MINOR compatibility support: **180 days** from release
- emergency security exception path: shorter window allowed with incident-level approval and immediate communication

Window policy:
- producer must support previous compatible version during overlap window,
- consumer readiness must be measured before end-of-support cutoff,
- if critical consumers lag, extension requires formal waiver and revised timeline.

## 2.4 Contract testing requirements

For each version change:
- schema lint + static validation,
- compatibility diff report (`old vs new`),
- consumer contract test matrix,
- sample payload golden tests for both current and previous supported versions.

Release block if:
- compatibility report shows unapproved breaking delta,
- required consumer tests missing or failing,
- version metadata absent in emitted payload.

---

## 3) Migration rollout strategy

## 3.1 Rollout phases

1. **Design + RFC**
- define change type (MINOR/MAJOR), impact, and target timelines.

2. **Dual-read / dual-write prep**
- producers emit both old/new formats where feasible,
- adapters/transforms introduced for legacy consumers.

3. **Canary migration**
- limited producer/consumer cohort switched to new version,
- monitor parse errors, semantic mismatches, latency impact.

4. **Progressive rollout**
- stepwise expansion by environment/cohort/service,
- hold points require SLO and error-budget checks.

5. **Cutover + stabilization**
- declare new version primary,
- keep fallback support through compatibility window.

6. **Decommission legacy path**
- retire old version only after governance criteria met.

## 3.2 Safety controls

Required controls:
- runtime feature flag for version switch,
- rollback toggle to prior schema path,
- strict parser metrics and error alarms,
- schema mismatch quarantine path for malformed payloads.

Cutover gate (minimum):
- parsing success >= 99.9% in canary,
- no unresolved critical incidents tied to migration,
- consumer readiness threshold achieved (see section 4).

## 3.3 Rollback strategy

Trigger rollback when:
- parser error spike > threshold,
- semantic drift impacts user-facing correctness,
- critical consumer failure in production.

Rollback actions:
1. switch producer default to prior version,
2. keep new-version ingestion logs for diagnosis,
3. open migration incident and halt rollout progression,
4. publish consumer advisory update.

---

## 4) Deprecation governance and communication

## 4.1 Deprecation lifecycle

`proposed -> announced -> deprecated -> end_of_support -> removed`

Requirements by phase:
- **announced**: publish changelog notice + migration guide
- **deprecated**: emit warnings in logs/headers/docs
- **end_of_support**: enforce cutoff date and block unsupported calls where applicable
- **removed**: archive docs and close migration tracking

## 4.2 Consumer readiness governance

Track per consumer:
- current schema version consumed,
- migration status,
- error rate under new version,
- owner/contact,
- target completion date.

Readiness thresholds:
- >= 95% of active traffic on new version before removal of old MAJOR,
- zero critical consumers unaccounted for,
- no unresolved Sev-1/Sev-2 linked to migration path.

## 4.3 Communication policy

Minimum communication package:
1. announcement note (what changes, why, when)
2. migration guide (mapping old->new fields, examples)
3. deprecation schedule (dates + support window)
4. rollback/escalation contact path

Channels:
- docs/changelog entry,
- engineering release notes,
- direct owner notification for impacted consumers.

Timing:
- initial notice at announcement,
- reminder at T-30 days,
- final notice at T-7 days,
- day-of-support-end notice.

## 4.4 Exception governance

Exceptions (window extension, temporary compatibility bypass) require:
- owner + reviewer approval,
- documented risk and mitigation,
- explicit expiry date,
- tracking ticket reference.

---

## 5) Operational metrics and alerts

Track:
- version adoption distribution by traffic share,
- parser/validation failure rates by schema version,
- dual-write divergence rate,
- consumer lag against schedule,
- deprecation warning volume.

Alert examples:
- unsupported version call rate > baseline threshold,
- migration error spike after rollout step,
- missed deprecation milestone without approved exception.

---

## 6) QA checklist

1. verify version bump type matches change matrix classification
2. verify compatibility report and contract tests pass
3. verify dual-read/dual-write behavior in canary
4. verify rollback toggle and incident path tested
5. verify deprecation communications published on schedule
6. verify removal only after readiness thresholds and approvals

---

## 7) Acceptance mapping (T709)

- **Schema evolution rules and compatibility windows**
  - Covered in section 2

- **Migration rollout strategy**
  - Covered in section 3

- **Deprecation governance and communication**
  - Covered in section 4
