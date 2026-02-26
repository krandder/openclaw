# WEBREDO-M2-10 — Resolution Outcomes Panel + Audit Trail Spec

Date: 2026-02-26 UTC  
Task: T648  
Parent: T597 (META-2)

## Objective

Define the Townhall surface that turns every resolved proposal/market into a deterministic, explainable outcome block with:

- canonical (non-ambiguous) payout + outcome rendering for downstream viewers,
- direct linkage to the audit trail that proves how the outcome was reached,
- integrated discrepancy handling so single-source drifts are caught before they become customer-visible.

---

## 1) Outcome dataset contract

### 1.1 `ResolutionOutcomeRecord` (payload contract)

Each row in the panel is sourced from a `ResolutionOutcomeRecord` that exposes the following fields:

- `resolutionId`, `proposalId`, `linkedMarketId`, `resolvedAt`, `resolutionVersion`
- `winningOutcomeId`, `outcomeLabel`, `resolutionType` (`automatic|oracle|manual`)
- `payoutPerOutcome[]` array (`outcomeId`, `payout`, `currency`, `denominator`, `precision`) so each share-class can be recomputed deterministically
- `totalPayout`, `contractPayoutCap`, `estrangedFraction` (if rounding adjustments were necessary)
- `sourceSummaries[]`: list of trusted sources (`onchain-settlement`, `snapshot-verification`, `indexer`, `operator-manual`) with `status`, `timestamp`, `referenceId`, `decimalHash`
- `canonicalSource`: the single source chosen after applying the precedence rules below
- `verificationStatus`: `confirmed`, `pending`, or `discrepancy`
- `discrepancySummary` (optional): brief natural-language reason for the flag (e.g., `onchain:0.52 vs indexer:0.50`)
- `auditRef`: pointer to the audit event (see section 3)
- `disclosureNote` (optional): text surfaced when manual judgment altered the outcome view

### 1.2 Payout / outcome correctness rules

1. **Source precedence:** prefer confirmed on-chain settlement events, fall back to verified snapshot link, then indexer, then curated operator input. Switching precedence requires a documented audit event.
2. **Deterministic tie-break:** if multiple sources are confirmed, choose the one with the highest `timestamp` and highest `integrityScore`, falling back to `referenceId` lexicographic order. The chosen `canonicalSource` is the only source rendered to end users.
3. **Confirmation gating:** show `winningOutcome` only when at least `2/3` of high-integrity sources agree or an operator override was executed with an audit note explaining why the override replaced a conflicting source.
4. **Payout math:** numbers must honor the `precision` field and round toward zero; any rounding adjustment is recorded in `estrangedFraction` and surfaced as a tooltip (`"Shares redistributed: 0.0002"`).
5. **Normalization:** represent every payout ratio in both human (`percent`, `token amount`) and machine (fraction/ratio) formats so downstream automations can rehydrate the canonical value.
6. **Freshness indicator:** expose the freshest `resolvedAt` plus `source freshness` per row and pin stale rows (freshness > defined SLA) to the top with an amber/red badge.
7. **Immutable references:** include chain tx hash, snapshot link hash, and indexer checkpoint hash; if any of these references change, a new `resolutionVersion` with a new `resolutionId` must be emitted (never mutate in place).

---

## 2) Panel rendering + interaction

### 2.1 Layout and placement

- Surface: `Townhall (settled outcomes)` tab—placed near the “Settled” segment described in T646.
- Panel headings: `Resolution`, `Winning Outcome`, `Payout (per share)`, `Verification`, `Status`, `Actions`.
- Defaults to `resolvedAt desc` sort with deterministic tie-breaker (see rule 2.2) so results never jump unexpectedly between refreshes.

### 2.2 Row breakdown

Each row contains:

1. **Resolution info column:** proposal title, `resolutionId`, linked market reference (clickable), and `resolvedAt` (both relative + ISO timestamp).
2. **Winning outcome column:** badge for `outcomeLabel`, `outcomeType`, and canonical payout ratio (`payoutPerOutcome` entry with tooltip for `denominator/precision`).
3. **Payout summary column:** `totalPayout`, per-outcome table (hover to expand) showing `payout`, `currency`, and any rounding adjustments. Include `maxStakeCap` if relevant.
4. **Verification column:** stacked badges for each `sourceSummary` with status (`confirmed|pending|failed`) and a freshness delta. The canonical source is highlighted and annotated with `auditRef` popover.
5. **Status column:** color-coded chip (`confirmed`, `manual override`, `discrepancy`, `pending review`). Each chip includes descriptive tooltip with quick explanation.
6. **Actions column:** icons for `View audit trail`, `Refresh sources`, `Open discrepancy`, `Share link` (with deterministic permalink).

### 2.3 Detail flyout

Clicking a row opens a side flyout with:

- `Outcome truth table` showing each source vs canonical values.
- `Audit evidence` list linking to `auditRef` (section 3) plus `timeline event` from T644.
- `Payout math` section showing raw decimals, rounding adjustments, and normalization formula.
- `Manual override metadata` (if applicable): operator identity, reason/review notes, `docs/ops/recovery/operator-overrides.md` link, and reference to `operator override command` used.
- `Discrepancy history`: previous mismatch logs with timestamps and auto/manual remediation notes.

### 2.4 Filters and deterministic sorting

- Filters: `status`, `resolutionType`, time window (`last 24h`, `week`, `custom`), and `market visibility` (public/private).
- Sorting options (stateful but deterministic): default `resolvedAt desc`, optional `payout`, `verificationStatus`, `marketName`. Stable sorting ensures no flapping when data streams arrive simultaneously.
- Refresh control: `Refresh sources` button re-fetches canonical dataset and re-triggers verification; it is rate-limited and guarded by role checks (only `operator`/`auditor` roles can run it).

---

## 3) Audit trail linkage

- Each row exposes `auditRef` that maps to an immutable audit event stored in the trace log with fields:
  - `eventId`, `timestampUtc`, `actorUserId`, `actorRole`, `action` (`resolution_recorded`, `resolution_verified`, `override_applied`, `discrepancy_acknowledged`)
  - `itemId` (proposal/market), `resolutionVersion`, `sourceReferences`, `discrepancySummary` (if present).
- The panel surfaces an `Audit trail` button that jumps to a drawer showing the raw log entry and links to related timeline entries described in the Proposal Detail Lifecycle spec (T644) so operators can see the handoff history.
- Audit drawer includes attachments: hashed snapshots of the canonical payload, linked `incidentId` if an incident/changelog captured the discrepancy, and any `operator override` commands executed with identity + reason (matching T617 policy).
- All audit interactions are read-only for auditors, while operators can add `review notes` (also audited) and escalate when necessary.

---

## 4) Discrepancy handling workflow

### 4.1 Detection

- A discrepancy is raised when:
  1. The canonical `payoutPerOutcome` diverges from the on-chain settlement by more than `epsilon` (configurable, default `0.001`), or
  2. Required sources are missing/fail (e.g., chain tx not yet indexed but snapshot claims settlement), or
  3. An operator override was executed without matching automated verification.
- Detection emits `resolution.discrepancy_detected` with metadata (`source`, `calculated`, `canonical`), and the panel immediately shows a red/orange status chip + `discrepancySummary`.

### 4.2 Operator triage

- On discrepancy rows, panel enables the following operator actions (role-gated):
  1. **Reconcile sources**: re-fetch all source references, re-run integrity checks, capped at 3 executions per hour.
  2. **Lock outcome**: temporarily mark the row as `under review` (prevents democratized copy) while the discrepancy is investigated.
  3. **Apply override**: if the discrepancy is due to data propagation issues and resolution must be released, the operator can trigger the manual override flow described in `docs/ops/recovery/operator-overrides.md`—this button preloads the resolution context (source data + reason prompt). Overrides require identity + reason (per T637) and always append a `datatype: override` entry to `auditRef`.
  4. **Escalate to incident**: open the existing incident workflow (links to operations queue) when the discrepancy remains unresolved beyond the SLA (default 10 minutes).

### 4.3 Viewer messaging + gating

- Until discrepancy is `resolved` by operator action or reconciliation, the row shows a persistent banner: "Outcome under review — payouts may change." This prevents downstream surfaces from claiming authority prematurely.
- Editable `disclosureNote` informs downstream surfaces what to show in read-only UIs and ensures the Townhall client knows whether to surface `pending review` messaging to the general audience.
- When resolved, the note is cleared and that state transition is logged in the `auditRef` so other surfaces know compliance has finished.

### 4.4 Escalation and postmortem

- Unresolved discrepancies that breach the SLA automatically create an `incident` (severity depends on severity of difference) and mark the row as `escalated` for cross-team awareness.
- The panel exposes the incident ID and `follow-up action` (e.g., `awaiting oracle correction`, `manual payout fix`, `chain reorg`), and the follow-up action is itself appended to the audit trail.
- If the incident requires pausing automated delivery of outcomes, operators may set `discrepancyFreeze` (tap into the override command macros) to keep stale data hidden while the fix is in progress.

---

## 5) Telemetry and KPIs

- Events:
  - `resolution.panel.rendered`
  - `resolution.row.opened`
  - `resolution.audit.opened`
  - `resolution.discrepancy.reconciled`
  - `resolution.override.invoked`
- KPIs:
  - Panel consistency rate (fraction of rows with confirmed canonical source)
  - Discrepancy resolution time (target < 10 min)
  - Audit trail access rate (operators should view audit for ≥ 75% of rows before accepting them)
  - Override rate (should be near 0 in stable periods; spikes trigger follow-up)

---

## 6) Acceptance mapping

- **Payout/outcome display correctness rules**: endure by the dataset contract (section 1) plus the deterministic precedence rules (sections 1.2 & 2.4).  
- **Full audit trail linkage**: satisfied by section 3 (auditRef mapping, link to proposal timeline, role gating, override logging).  
- **Discrepancy handling workflow**: fulfilled by section 4 (detection, operator triage, gating, escalation) with references to the operator override policy in docs/ops/recovery/operator-overrides.md.
