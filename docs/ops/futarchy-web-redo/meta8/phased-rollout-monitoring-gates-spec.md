# WEBREDO-M8-10 — Phased rollout with monitoring gates spec

Date: 2026-02-28  
Task: T732  
Parent: T603 (META-8)

## Objective

Define a phased rollout model with progressive traffic exposure, explicit monitoring gates, and deterministic halt/rollback behavior for WEBREDO surfaces.

---

## 1) Scope

In scope:
- phase definitions with traffic percentages,
- gate metrics and halt thresholds,
- rollback automation + manual playbook references.

Out of scope:
- feature design changes unrelated to rollout safety,
- provider-specific deployment engine syntax.

---

## 2) Phase definitions + traffic percentages (required)

### 2.1 Rollout phases

Recommended baseline phases:
- **Phase 0 (dark/canary-internal):** 0% public, internal/testing traffic only,
- **Phase 1 (external canary):** 1–5% eligible traffic,
- **Phase 2 (limited ramp):** 10–25% traffic,
- **Phase 3 (broad ramp):** 50–75% traffic,
- **Phase 4 (full):** 100% traffic.

Percentages are policy defaults and can be tightened for high-risk releases.

### 2.2 Eligibility and targeting rules

Traffic assignment must be deterministic:
- stable user/session bucketing key,
- consistent cohort membership across sessions where possible,
- explicit include/exclude lists for internal, partner, and high-risk cohorts.

No random per-request oscillation between phases.

### 2.3 Cross-surface rollout alignment

For futarchy/townhall/fao/markets:
- allow either coordinated phase advancement or surface-specific advancement,
- document dependency ordering when one surface requires another at matching phase,
- block dependent surface promotion if upstream surface gate fails.

### 2.4 Advancement cadence

Minimum dwell time per phase must be configured (e.g., >=30m or >=N requests) before eligible promotion evaluation.

### 2.5 Phase state model

State enum per surface release:
- `pending`, `active`, `hold`, `halted`, `rolled_back`, `complete`.

All transitions require event logging with actor/system reason.

---

## 3) Gate metrics and halt thresholds (required)

### 3.1 Required gate metric families

Each phase gate must evaluate:
- availability (error rate, success rate),
- latency (p95/p99),
- transaction correctness (submit/confirm/fail ratios),
- data integrity drift indicators,
- client-side stability (frontend error rate),
- business-critical KPI regression guards.

### 3.2 Threshold classes

Define thresholds per metric:
- **warn threshold** (observe/hold),
- **halt threshold** (automatic halt),
- optional **critical threshold** (immediate rollback trigger).

Thresholds must be versioned and release-attached.

### 3.3 Windowing and sample adequacy

Gate decisions require:
- rolling observation windows (e.g., 5m/15m),
- minimum sample size before promotion,
- confidence checks to avoid promotion on low-volume noise.

### 3.4 Multi-metric gate decision rule

Promotion rule example:
- promote only if all critical metrics pass,
- hold if any warn threshold exceeded,
- halt if any halt threshold exceeded.

Decision policy must be deterministic and machine-evaluable.

### 3.5 Halt behavior

On halt threshold breach:
- freeze phase advancement,
- optionally reduce traffic to previous safe phase,
- notify on-call/release owners with metric evidence,
- require explicit ack to resume progression.

---

## 4) Rollback automation/manual playbook references (required)

### 4.1 Automated rollback triggers

Automated rollback may trigger on:
- critical metric breach sustained beyond short debounce,
- hard availability drop,
- transaction correctness failure above threshold,
- safety policy breach signals.

### 4.2 Automated rollback actions

Automation must support:
- immediate traffic shift to last-known-good artifact,
- cache/session invalidation steps if needed,
- post-rollback health verification checks,
- rollback completion event emission.

### 4.3 Manual rollback playbook requirements

Manual playbook must include:
- trigger criteria and authority model,
- step-by-step rollback commands/actions,
- validation checklist after rollback,
- communication/escalation template,
- criteria for re-attempting rollout.

### 4.4 Roll-forward vs rollback decision aid

Playbook must define when to:
- rollback immediately (user-impacting or correctness issues),
- hold + patch + roll-forward (non-critical contained issues),
- freeze at current phase pending investigation.

### 4.5 Reference artifacts

Required references in rollout record:
- automation policy/version ID,
- manual playbook document ID/link,
- last-known-good artifact digest,
- incident/runbook ticket IDs.

---

## 5) Observability, audit, and governance

Emit structured rollout events:
- `rollout.phase_started`,
- `rollout.gate_evaluated`,
- `rollout.phase_promoted`,
- `rollout.halted`,
- `rollout.rollback_automated`,
- `rollout.rollback_manual`,
- `rollout.completed`.

Required fields:
- release id + artifact digest,
- surface/subdomain,
- phase + traffic percentage,
- gate metric snapshot and decision,
- actor/system initiator,
- timestamp + correlation id.

---

## 6) QA checklist

Must verify:
- phase model and percentages are explicit and deterministic,
- gate metrics and thresholds are measurable and enforce halt behavior,
- rollback automation and manual playbooks are referenced and testable,
- audit trail fully reconstructs rollout decisions.

---

## 7) Acceptance mapping

This spec satisfies T732 acceptance by defining:

- **Phase definitions + traffic percentages**: multi-phase model, deterministic targeting, dwell cadence, and cross-surface sequencing.
- **Gate metrics and halt thresholds**: required metric families, threshold classes, sample/window rules, and deterministic promotion/hold/halt decisions.
- **Rollback automation/manual playbook references**: automated triggers/actions, manual rollback playbook requirements, and required reference artifacts.
