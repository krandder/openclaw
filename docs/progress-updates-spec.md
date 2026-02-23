# Progress Updates — UX Spec (v1)

This spec defines what a **routine progress update** must look like, when it should be **silent**, and how to treat **critical alerts**.

## Goals
- Reduce noise: **delta-only** updates.
- Increase trust: every update contains **concrete evidence**.
- Prevent duplicates: compatible with outbound idempotency/dedup.
- Keep critical signals audible.

## Message Types

### 1) Routine Progress Update (default)
Used by scheduled progress pings/digests.

**Must be delta-only:** if there is no meaningful change since last update, the emitter must output `NO_REPLY` (or equivalent “no send”).

### 2) Critical Alert
Used for user-action-required blockers, security issues, service down, or data loss risk.

Critical alerts may be sent even if “no delta” (because urgency is the delta). They may override silence mode.

## Structured Format (required)

A routine progress update message MUST contain the following sections (order is flexible, but headings must be present):

- `Hypothesis:`
- `Action:`
- `Evidence:`
- `Conclusion:`
- `Next:`

### Content rules
- **Hypothesis:** a testable claim about what is true or what will fix/advance the task.
- **Action:** exact command(s) run, file(s) changed, or API call made.
- **Evidence:** concrete outputs and pointers (paths, IDs, counts, exit codes). Never “seems/looks like” without referencing evidence.
- **Conclusion:** what we now know / what changed.
- **Next:** the next experiment/step; if blocked, name the dependency precisely.

### Evidence requirements
Evidence must include at least one of:
- A file path that exists (e.g., `scripts/outbound_dedup.py`)
- A command output snippet (e.g., `tests pass: 2`)
- An identifier (cron id, task id, session key)

### Delta-only definition
A “delta” is at least one of:
- Task status change (pending→in-progress, in-progress→done, →blocked)
- New artifact created/modified (code/doc/test)
- New measurement captured (logs, counts, reproduction)
- Blocker state change (new blocker, resolved blocker, dependency clarified)

Non-deltas (must be silent):
- Repeating the same status without new evidence
- “Still working on it” messages
- Wrapper reminders with no new content

## Silence & Notification Policy

### Routine updates
- Must be delivered **silent** (Telegram: `silent=true`).
- Must pass outbound dedup with a stable delta key.

### Critical alerts
- May be delivered **audible** (Telegram: `silent=false`) when:
  - Human action is required to proceed, or
  - A service is down / data loss risk exists, or
  - Security anomaly detected.

## Idempotency / Dedup Guidance
- Compute a stable **delta key** that excludes timestamps.
- Recommended key material:
  - `{taskId, taskStatus, artifactPathsChangedHash, blockerSignature}`
- Use `scripts/outbound_dedup.py --delta-file … --window-seconds …`.

## Linting Contract
Automations that emit progress updates should be validated by a linter:
- Ensure all required headings exist.
- Ensure Evidence section is non-empty.
- Ensure message is not sent when marked as “no delta”.

See: `scripts/progress_update_lint.py` and tests under `tests/`.
