# T707 — Data QA Checks for Pool Classification Correctness

Date: 2026-02-27 UTC  
Task: T707  
Parent: T601 (META-6)

## Objective

Specify quality-assurance checks that validate pool classification correctness, detect anomalies early, and define triage workflow for classification mismatches before they impact user-facing surfaces.

---

## 1) Scope and QA goals

In scope:
- pool classification labels used in Markets and supporting analytics,
- source-to-derived classification pipeline checks,
- anomaly scoring and mismatch triage process.

QA goals:
1. prevent incorrect pool type assignment,
2. catch edge-case and drift failures quickly,
3. route mismatches to correct owners with reproducible evidence.

---

## 2) Classification rules and edge-case tests

## 2.1 Canonical classification fields

Each pool record must include:
- `poolId`
- `chainId`
- `marketId` (nullable if unlinked)
- `poolType` (canonical enum)
- `liquidityModel`
- `assetSet`
- `isActive`
- `createdAt`, `updatedAt`
- `classificationVersion`
- `classificationSource` (`rule_engine|manual_override`)

## 2.2 Baseline rule checks

Required deterministic checks:
1. `poolType` must be in allowed enum set.
2. `poolType` must be derivable from source attributes via current rule version.
3. `liquidityModel` and `poolType` pair must be valid according to compatibility matrix.
4. inactive/archived pools cannot be surfaced as active-tradable class.
5. manual override must include owner + reason + expiry/review timestamp.

## 2.3 Edge-case test matrix

Test cases (minimum):

1. **Missing attributes**
- input missing key attributes (`assetSet`, `liquidityModel`)
- expected: `classification_incomplete` flag; no confident class assignment.

2. **Conflicting attributes**
- source values imply two different classes
- expected: mismatch flag + anomaly score increase.

3. **Cross-chain duplicate pool IDs**
- same `poolId` on different `chainId`
- expected: chain-scoped uniqueness preserved; no accidental merge.

4. **Stale metadata classification**
- classification generated from outdated source revision
- expected: stale classification warning + reclassify required.

5. **Manual override expiration**
- override past expiry timestamp
- expected: automatic fallback to rule-engine classification + review alert.

6. **Backfill/replay events**
- historical events replayed out of order
- expected: deterministic final class from latest valid event order.

7. **Unsupported new pool format**
- unseen liquidity model appears
- expected: quarantine class + triage ticket creation.

## 2.4 Regression suite policy

- run edge-case tests in CI for every classification-rule change.
- snapshot expected outputs by classification version.
- block release on any high-confidence classification regression.

---

## 3) Anomaly score criteria

## 3.1 Scoring dimensions

Anomaly score range: `0–100` (higher = more suspicious).

Dimensions:
- rule confidence gap (`0–30`)
- source completeness deficit (`0–20`)
- cross-source disagreement (`0–20`)
- temporal drift/staleness (`0–15`)
- override risk factors (`0–15`)

## 3.2 Severity bands

- `0–19`: normal
- `20–39`: low anomaly (monitor)
- `40–59`: medium anomaly (queue for triage)
- `60–79`: high anomaly (priority triage)
- `80–100`: critical anomaly (immediate action + optional quarantine)

## 3.3 Trigger criteria examples

Increase anomaly score when:
- classification differs from previous stable class without matching source-change evidence,
- key source fields absent or null for active pools,
- multiple sources disagree on liquidity model/asset mapping,
- manual override applied repeatedly without closure.

Critical trigger examples:
- active pool classified into incompatible tradable class,
- classification mismatch affects user-visible route or risk controls,
- anomaly spike above baseline x3 in rolling 15-minute window.

---

## 4) Triage workflow for mismatches

## 4.1 Intake and routing

When mismatch/anomaly threshold is hit:
1. create triage record with pool identifiers and evidence snapshot,
2. assign severity based on anomaly band + user impact,
3. route owner:
   - data platform owner for pipeline/source issues,
   - domain/product owner for rule semantics,
   - on-call engineer for production impact.

## 4.2 Triage states

`new -> validated -> investigating -> fix_pending -> fixed -> verified -> closed`

Rules:
- `critical` anomalies must be acknowledged within 15 minutes.
- `high` anomalies acknowledged within 1 hour.
- every state transition logs actor, timestamp, and note.

## 4.3 Immediate mitigations

Allowed mitigations before full fix:
- quarantine misclassified pool from sensitive user surfaces,
- apply time-boxed manual override with explicit owner,
- disable affected classification-dependent feature path.

## 4.4 Closure requirements

A mismatch may close only when:
- root cause documented,
- corrective change deployed or accepted override recorded,
- regression test added/updated,
- impacted records revalidated,
- incident/task link attached.

---

## 5) Telemetry and operational controls

Track:
- mismatch count by class and chain,
- anomaly score distribution over time,
- manual override count and aging,
- mean time to acknowledge (MTTA) and resolve (MTTR),
- repeat mismatch rate by pool.

Alerting suggestions:
- any critical anomaly => page on-call,
- sustained high anomaly rate above baseline for 30 min => incident warning,
- override backlog older than 7 days => governance alert.

---

## 6) QA checklist

1. verify rule compatibility matrix coverage for all supported pool types
2. verify edge-case matrix passes for current classification version
3. verify anomaly scoring dimensions compute deterministically
4. verify severity band routing and triage SLA behavior
5. verify quarantine/manual-override controls are auditable
6. verify closure requires regression test evidence

---

## 7) Acceptance mapping (T707)

- **Classification rules and edge-case tests**
  - Covered in section 2

- **Anomaly score criteria**
  - Covered in section 3

- **Triage workflow for mismatches**
  - Covered in section 4
