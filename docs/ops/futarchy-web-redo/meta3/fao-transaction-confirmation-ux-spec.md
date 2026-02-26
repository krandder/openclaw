# WEBREDO-M3-05 — FAO Transaction Confirmation UX Spec

Date: 2026-02-26 UTC  
Task: T661  
Parent: T598 (META-3)

## Objective

Design the FAO transaction confirmation experience so users always know where a treasury action sits (pre-submit, on-chain, mined, finalized), what to do next in every state, and how failures/stuck transactions are surfaced with deterministic reconciliation states.

---

## 1) State model

The confirmation experience exposes four canonical states plus explicit failure/stuck variants:

1. **Pre-submit (`pre_submit`)** – user has reviewed the transaction payload but has not hit `Submit`. UI shows editable summary, cost/wallet info, and `Confirm` CTA. Next actions: `Edit payload`, `Estimate gas`, `Schedule submit`.
2. **Submit pending (`submitted`)** – transaction was signed/submitted but the network has not yet acknowledged receipt. Indicators: spinner + `Transaction submitted; waiting for mempool`. Next actions: `Copy tx ID`, `Cancel (if supported)`, `View guardrails`.
3. **Mined (`mined`)** – transaction reached a block but may still await finality (TBD based on confirmations). Show block hash, confirmations count, `estimated finality ETA`. Next actions: `View block`, `Refresh confirmations`, `Highlight contingency plan (e.g., re-org)`. Automatically transition to Finalized after required confirmations or to failure/reorg state if chain reorganizes.
4. **Finalized (`finalized`)** – transaction considered final (confirmed threshold reached). Show green result banner, outcome summary, any resulting treasury updates, and link to `FAO ledger entry` or `Townhall view`.

Additional states derived from failure/stuck paths:
- **Failure (`failed`)**: triggered when the chain rejects the tx (gas too low, replaced, reverted). Display clear error reason (linked to node response) plus recommended next actions: `Retry with adjusted gas`, `Open support ticket`, `View previous version`.
- **Stuck (`stuck`)**: transaction still pending beyond SLA (e.g., 5 min w/o confirmations). Show amber warning, include `bump gas` option (via `speed up`), `Cancel` if wallet supports, and autosuggest next check-in (e.g., `Check status in 30s`). A `reconcile` button triggers the deterministic reconciliation (fetches mempool + chain) and surfaces whether the tx was broadcast or replaced.

Each UI state includes metadata (transaction hash, nonce, signed payload checksum, target contract). The status banner includes an ARIA label (e.g., `Transaction waiting for confirmation`). State transitions are deterministic and timestamped; repeated refresh uses the same `txId` to lookup state snapshot, so the user always sees consistent messaging.

---

## 2) UI treatments per state

### 2.1 Pre-submit layout
- Summary panel shows action, funding bucket, proposed outcome (settlement, redistribution, allocation). If policy requires multi-sig, show `Waiting for other approver` badge.
- CTA grid: `Submit now`, `Schedule for later`, `Save as draft`. Each action records proof-of-intent (timestamp, signer identity) in telemetry.

### 2.2 Submit pending diagnostics
- Primary strip: spinner, tx ID, `Waiting for network`. Provide deterministic ETA calculated from current gas and average block time.
- Secondary info: `Network health` badge (from RPC/validators), `Gas price recommendation` (locked at submit time). Panel links to `WHY it's pending` (e.g., `Gas price too low for current market average`).

### 2.3 Mined view
- Show minted block number, number of confirmations, and a `finality threshold` tracker (progress bar). Use deterministic increments: each confirmation increments tracker by `1/threshold`.
- Provide `View on block explorer` link, `Reorg protection status` text, and `Next action` suggestions (e.g., `Wait for 12 confirmations` or `Consider re-org plan if old block detected`).

### 2.4 Finalized summary
- Show success badge plus outcome summary (`Assigned 1,000 tokens to grant`). Provide links to ledger entries and `Townhall proposal outcome`. Show timeline of all states traversed.
- Offer `Start new transaction` and `Talk to treasury ops` actions if anomaly flagged.

### 2.5 Failure & stuck interventions
- Failure card includes dominant error, raw node message, `Suggested fix` (re-send, re-check parameters). Provide `Retry` button that reuses the same metadata but increments `attempt` counter (for audit). Buttons are disabled when no gas/balance.
- Stuck card includes `Bump gas` (deterministic increments) and `Cancel from wallet` plus `Rollback plan` summary (if applicable). All action buttons record telemetry to show when/why user intervened.

---

## 3) Reconciliation and telemetry

- The UX polls a deterministic reconciliation endpoint (`/transactions/{txId}/status`) that returns {state, confirmations, latestBlockHash, errorCode, lastUpdatedAt}. The UI highlights `stale` state (>15s without update) via a banner.
- Telemetry events: `transaction.intent.started`, `transaction.submitted`, `transaction.mined`, `transaction.finalized`, `transaction.failed`, `transaction.reconciled`, `transaction.manual-intervention`. Each event includes context (proposalId, operatorId, gas metrics).
- For stuck/failure paths, log the manual action (e.g., `retry`, `cancel`) with deterministic payload so audit matches acceptance criteria.

---

## 4) Acceptance mapping

- **State model (pre-submit/submit/mined/finalized)**: Section 1 defines these states plus determinism and ensures each has actionable guidance and consistent metadata.  
- **Failure/stuck handling**: Section 1 (failure/stuck variants) plus Section 2.5 describe how to surface errors, provide recovery prompts, and expose `reconcile` actions.  
- **Next actions per state**: Each state in Section 2 lists explicit actions (edit/schedule, copy tx, bump gas, view ledger, etc.) so operators know what to do without guessing.  

---

## 5) Next steps

1. Implement reconciliation endpoint and embed deterministic polling in FAO UI.  
2. Hook the telemetry events to the Townhall `operations-dashboard`.  
3. Validate UX with FAO product designers and link to proposal timeline (T644) for deep audit traces.  

Once live, operators will never be uncertain about a treasury transaction’s finality or how to act when problems surface.