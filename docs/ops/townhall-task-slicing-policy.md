# Townhall Task Slicing Policy (UI-first)

## Goal
Ensure each executed Townhall task produces a visible, verifiable improvement on the live interface whenever feasible.

## Slice acceptance checklist (must pass before marking done)
1. **Visible delta:** at least one user-visible UI/API behavior changed on `:3001` (or explicitly documented as non-UI infra prerequisite).
2. **Deterministic evidence:** include one validation command or endpoint check with expected result.
3. **Narrow scope:** task touches one vertical slice (UI + minimal backend support) rather than broad refactors.
4. **Rollback clarity:** changed files are isolated enough to revert without collateral edits.
5. **Log quality:** TASK_LOG line includes `what changed`, `why it matters`, and `next`.

## Priority rule for Townhall backlog
- Prefer tasks that can ship in one worker run with clear browser/API proof.
- Defer broad umbrella work unless split into concrete child tasks first.

## Worker execution pattern
- Start task -> implement smallest user-facing increment -> validate quickly (`/healthz`, `/api/*`, or browser snapshot) -> log proof.
- If no visible delta can be produced within one run, split task and continue with the smallest runnable child.

## Audit heuristic (for the next 5 Townhall task logs)
- At least 4/5 entries should include explicit live-surface evidence (UI route/API output/test result).
- If heuristic fails, split large tasks earlier and reduce scope per run.
