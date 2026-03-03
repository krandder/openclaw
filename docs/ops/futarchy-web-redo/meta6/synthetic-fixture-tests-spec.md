# WEBREDO-M6-10 — Synthetic Fixture Tests Spec (known proposal fixtures)

Date: 2026-03-03  
Task: T710  
Parent: T601 (META-6)  
Status: Execution-ready

## Objective

Define a deterministic synthetic test suite using known proposal fixtures to detect regressions in indexing, computation, and presentation behavior.

---

## 1) Scope

In scope:
- fixture catalog and expected outputs,
- deterministic pass/fail criteria,
- CI gating recommendations and escalation policy.

Out of scope:
- production data migration,
- ad-hoc exploratory tests without fixed fixtures.

---

## 2) Fixture catalog and expected outputs (required)

## 2.1 Fixture catalog structure

Each fixture entry must include:
- `fixtureId` (stable unique id),
- source payload(s) and metadata version,
- input window/cursor boundaries,
- expected normalized records,
- expected aggregates/derived metrics,
- expected API/UI contract outputs (if applicable).

Catalog must be versioned and immutable per released test baseline.

## 2.2 Fixture classes

Minimum fixture classes:
- **happy-path proposals** (standard lifecycle),
- **boundary fixtures** (min/max values, edge timestamps),
- **conflict/reorg-like fixtures** (out-of-order or duplicated signals),
- **degraded-provider fixtures** (fallback path expectations),
- **historical regression fixtures** (previously failing cases).

## 2.3 Expected output specification

Expected outputs must be explicit and machine-verifiable:
- exact canonical JSON snapshots where strict equality is required,
- deterministic ordering guarantees for arrays/collections,
- tolerance-bounded numeric fields only where explicitly approved,
- required/forbidden fields and nullability constraints.

No ambiguous "looks correct" validation.

## 2.4 Snapshot normalization rules

Before assertion, test harness must normalize by policy:
- canonical key order,
- normalized numeric precision/scale policy,
- normalized timestamp format/timezone,
- deterministic sort keys for collections.

Normalization policy version must be emitted in test artifacts.

## 2.5 Fixture ownership and update discipline

Fixture changes require:
- rationale note linked to regression/feature change,
- regenerated expected outputs via approved script,
- reviewer sign-off for baseline updates,
- changelog entry indicating impact scope.

---

## 3) Deterministic pass/fail criteria (required)

## 3.1 Determinism requirements

A test run is deterministic only if:
- repeated runs against same code + fixtures + environment produce identical results,
- no live network dependency in fixture mode,
- random/time-dependent behavior is seeded/frozen.

## 3.2 Pass criteria

Suite passes only when all are true:
- all fixture assertions pass,
- no unexpected diffs in strict snapshots,
- tolerance-checked values remain within allowed bounds,
- no missing fixtures from required classes,
- test artifact generation succeeds.

## 3.3 Fail criteria

Suite fails on any of:
- snapshot mismatch on strict fields,
- ordering drift where order is contract-significant,
- invariant violation (counts, sums, monotonicity, referential links),
- fixture parse/normalization errors,
- non-deterministic output across repeated runs.

## 3.4 Flake handling policy

If non-determinism is detected:
- mark run failed (do not auto-pass on retry),
- collect diff between runs with seed/environment metadata,
- classify as deterministic regression and block merge until fixed.

## 3.5 Reproducibility contract

Required run metadata:
- commit SHA,
- fixture catalog version,
- normalization policy version,
- runtime/toolchain versions,
- deterministic seed.

Metadata must be stored with artifacts for every CI run.

---

## 4) CI gating recommendations (required)

## 4.1 Gate tiers

Recommended CI gating:
- **PR gate (required):** core fixture subset + deterministic checks,
- **merge/main gate (required):** full fixture suite,
- **nightly deep gate (recommended):** expanded historical/regression fixture corpus.

## 4.2 Block/allow rules

CI must block merge when:
- required fixture classes missing or failing,
- deterministic checks fail,
- snapshot baseline changed without approved fixture update rationale.

CI may allow with warning only for:
- non-critical tolerance warnings explicitly configured as non-blocking.

Fail-closed gate rule:
- if fixture catalog version, normalization policy version, or expected snapshot artifacts are missing/unreadable, pipeline result is `failed` (no implicit skip/pass for synthetic suite).

## 4.3 Artifact and diff publication

Each CI run must publish:
- pass/fail summary by fixture class,
- failing fixture ids,
- expected vs actual diff artifacts,
- reproducibility metadata block.

## 4.4 Baseline update workflow

When intentional output changes occur:
- run approved baseline refresh command,
- include fixture delta summary in PR,
- require explicit reviewer approval labeled `fixture-baseline-ack`,
- rerun deterministic suite to confirm stable new baseline.

## 4.5 Escalation recommendations

Escalate to incident/release owners when:
- deterministic suite fails on main branch,
- fallback/degraded-provider fixture class regresses,
- repeated flake signatures appear across commits.

---

## 5) QA checklist

Must verify:
- fixture catalog covers required classes and stable IDs,
- expected outputs are explicit, normalized, and machine-verifiable,
- pass/fail logic is deterministic and fail-closed on flake,
- CI gates block unsafe merges and publish actionable diffs.

---

## 6) Acceptance mapping

This spec satisfies T710 acceptance by defining:

- **Fixture catalog and expected outputs**: fixture schema, class coverage, snapshot normalization rules, and update governance.
- **Deterministic pass/fail criteria**: explicit pass/fail conditions, flake handling, and reproducibility metadata contract.
- **CI gating recommendations**: PR/main/nightly gate tiers, merge block rules, artifact publication, and baseline update workflow.
