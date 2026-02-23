# Townhall Parallel Work Protocol (UI/API/Docs)

## Objective
Ship Townhall features faster by splitting independent read-only discovery/design work across sub-agents, while keeping all repository writes in the parent Task worker.

## Scope Split Template

### Track A — UI (coder)
- Inputs: target screens, existing components, acceptance criteria.
- Output: implementation plan + file-level impact map + optional unified diff draft.

### Track B — API/Data (coder)
- Inputs: current routes/schema/services.
- Output: endpoint/data-contract proposal + migration notes + optional unified diff draft.

### Track C — Docs/QA (researcher)
- Inputs: product intent and expected user journeys.
- Output: concise QA checklist, edge cases, and release notes draft.

> Run max **2** sub-agents concurrently on this host. Queue the third track if needed.

## Hard Guardrails
- Sub-agents are read-only: no file writes, no patch apply, no shell/exec.
- No OpenClaw control tools and no external messaging.
- Parent worker is the **single writer** for tasks.json, TASK_LOG.md, 5WHY.md, and code/doc edits.
- If host safe mode is enabled, do not spawn sub-agents.

## Standard Spawn Prompt Contract
Each sub-agent request must include:
1. Deliverable in 5–10 lines summary.
2. Unified diff text when suggesting code (`diff --git ...`).
3. Explicit next steps for parent worker to apply and verify.
4. Constraint reminder: read-only, no shell, no writes, no outbound messages.

## Merge Workflow (Parent Worker)
1. Start from selected task objective + acceptance criteria.
2. Spawn up to 2 independent sub-agents for >2 minute analysis/design steps.
3. Immediately persist task→session mapping with `agent_map_update.py` for each child session.
4. Treat completion payloads delivered back into the current worker session as canonical results (do not depend on `sessions_history`).
5. Wait for both outputs; reject stale/ambiguous proposals.
6. Consolidate into one change plan; apply edits manually in parent.
7. Verify with deterministic checks/tests.
8. Log evidence in TASK_LOG and update task state.

## Pilot Run Plan (for T274 acceptance)
- Pilot target: one Townhall slice with clearly separable UI and API tracks.
- Spawn 2 sub-agents in parallel:
  - `coder`: UI implementation impact map + draft diff.
  - `researcher`: API contract/edge-case review + verification checklist.
- Parent worker merges outputs into a single implementation patch and records validation evidence.

## Done Criteria for T274
- Protocol documented (this file).
- At least one pilot run executed with 2 parallel sub-agents.
- Parent merge/apply completed with evidence logged in TASK_LOG.

## Deterministic verification snippet (agent map)
```bash
python3 - <<'PY'
import json
p='/home/ubuntu/.openclaw/workspace/data/task-dashboard/agent_map.json'
m=json.load(open(p))
print(m.get('<task-id>'))
PY
```

Expected: non-empty mapping containing `sessionKey` and a `label` like `T<id> <agent>`.

## Related execution policy
- UI-first slicing policy for Townhall backlog: `docs/townhall-task-slicing-policy.md`.
- Parent worker should prefer smallest shippable vertical slice with visible evidence per run.

## Pilot Merge Notes (2026-02-17)
- Parent merged T274 pilot outputs from both child sessions and kept single-writer apply policy.
- Role lock for this pilot: `coder=UI merge-checklist reliability`, `researcher=API and protocol QA`.
- Parent merge checklist additions for future runs:
  - If `agent_map_update.py` fails, stop merge and retry mapping before proceeding.
  - Record accepted/rejected proposal items in TASK_LOG for auditability.
  - When merge introduces a durable policy decision, log it in DECISIONS.md.
- This note is the parent-applied merge artifact for the T274 pilot completion evidence.

