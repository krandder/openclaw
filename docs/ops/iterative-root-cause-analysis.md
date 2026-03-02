# Iterative Root Cause Analysis (iRCA)

## Status: Idea / RFC

## Problem

Traditional automated "5 Whys" doesn't work well with LLMs. A single prompt
asking "keep asking why" produces shallow causal chains:

> Service crashed → bug → developer mistake → insufficient testing → ...

This is useless. The agent is reasoning in circles without new information.

## Observation

On 2026-03-02, we manually ran what turned out to be an effective root cause
analysis on a ghost `openclaw-task-executor.service` that ran undetected for
weeks. The process looked like this:

1. **Pass 1** — Investigate the specific incident. Audit the machine. Discover
   the ghost service exists at the system level alongside the user-level
   replacement.
2. **Pass 2** — Ask: is this a one-off or a pattern? Realize there's no
   inventory of what infrastructure SHOULD exist. Build a declarative manifest
   and a drift reconciler.
3. **Pass 3** — Run the new reconciler. It immediately surfaces 5 additional
   drift findings (crash-looping bots, services not enabled for boot, a
   service with a deleted script that had crash-looped 4,152 times).
4. **Pass 4** — Investigate and fix each finding individually.
5. **Pass 5** — Re-run the reconciler. Zero drift. Clean state verified.

**Key insight**: each pass had new evidence that the previous pass produced —
either by building a new tool, changing machine state, or narrowing the
investigation. The agent wasn't re-asking "why" in a loop; it was acting, then
re-investigating with fresh data.

## Proposed Design: 5 Timed Passes

Instead of a single "5 Whys" prompt, run 5 separate agent invocations with
gaps between them. Each pass is a fresh context window with a carefully scoped
prompt and full machine access.

### Pass 1: Triage + Evidence Collection
- **Trigger**: Incident reported (via `incident.py`, reconciler, watchdog, etc.)
- **Prompt**: "Investigate this incident. Collect evidence from the machine
  (logs, systemd state, process list, config files). Identify the immediate
  cause. Apply a tactical fix if safe. Document what you found."
- **Output**: Evidence summary, immediate fix (if any), hypothesis about deeper
  cause.
- **Wait**: 5–15 minutes (let the fix take effect, let monitoring run).

### Pass 2: Pattern Recognition
- **Trigger**: Timer fires after wait period.
- **Prompt**: "Review Pass 1 findings. Is this a one-off or part of a pattern?
  Check if similar incidents have occurred before (search `data/incidents/`).
  Check if the same class of problem could exist elsewhere on this machine.
  If systemic, propose a detection mechanism."
- **Output**: Pattern analysis. If systemic: a concrete proposal for a new
  check, manifest entry, or watchdog rule.
- **Wait**: 15–30 minutes (time to build detection if proposed).

### Pass 3: Build Detection + Scan
- **Trigger**: Timer fires. Only runs if Pass 2 identified a systemic issue.
- **Prompt**: "Implement the detection mechanism proposed in Pass 2. Run it.
  Report what it finds."
- **Output**: New detection tool/check + scan results showing related issues.
- **Wait**: 10–15 minutes.

### Pass 4: Remediate Related Findings
- **Trigger**: Timer fires. Only runs if Pass 3 found related issues.
- **Prompt**: "Fix the related findings from Pass 3, one at a time. For each:
  investigate, understand the specific cause, apply the fix, verify."
- **Output**: Fix log for each related finding.
- **Wait**: 5–10 minutes.

### Pass 5: Verify Clean State
- **Trigger**: Timer fires.
- **Prompt**: "Re-run all detection (reconciler, watchdog, the new check from
  Pass 3). Verify the original incident and all related findings are resolved.
  If anything remains, document it for human review."
- **Output**: Clean/not-clean verdict. Summary of entire investigation for the
  incident record.

### Total wall-clock time: ~1–2 hours for a full root cause cycle.

## Why This Works (and 5 Whys Doesn't)

| 5 Whys (single prompt) | iRCA (5 timed passes) |
|---|---|
| Agent reasons from fixed information | Each pass generates new evidence |
| Causal chain is speculative | Causal chain is empirical (machine access) |
| Stops at "developer mistake" | Stops at systemic fix (new detection, manifest entry) |
| Single context window → anchoring | Fresh context each pass → no anchoring |
| No verification | Final pass verifies clean state |

The "timed" aspect is critical:
- **Gaps between passes** let fixes take effect and monitoring catch new data
- **Fresh context** prevents the agent from anchoring on its first hypothesis
- **Separate prompts** let each pass have a tightly scoped objective instead of
  a vague "keep investigating"

## Integration Points

- **Incident pipeline**: `data/incidents/*.jsonl` → `incident_ingest.py` →
  `incidents.db` → dashboard. iRCA findings feed back into the same pipeline.
- **Taskcore**: Each pass could be a taskcore task with dependencies
  (Pass 2 blocked by Pass 1, etc.). Budget per pass prevents runaway compute.
- **Drift reconciler**: Pass 2/3 might add entries to
  `infra/infrastructure-manifest.yaml` or build new reconciler checks.
- **Existing lifecycle**: Fits into `incident-lifecycle.md` states:
  Pass 1 = open → mitigated, Pass 5 = mitigated → verified.

## Open Questions

- **Compute cost**: 5 full agent invocations per incident is expensive. Should
  this only trigger for error/critical severity? Or a manual escalation?
- **Scope control**: How to prevent Pass 3 from building overly broad detection
  that generates noise? Needs guardrails on what an agent can add to the
  manifest.
- **Human checkpoints**: Should Pass 2→3 (building new detection) require human
  approval before proceeding? The reconciler philosophy is "detect, don't
  enforce" — but iRCA Pass 3 creates new detection.
- **When to skip passes**: If Pass 2 concludes "this is a one-off", Passes 3–4
  should be skipped. Need clear skip criteria in the prompts.
- **Evidence format**: What structured format should each pass produce so the
  next pass can consume it without losing signal? JSONL? Markdown in a
  per-incident directory?

## Prior Art

- The existing `incident-lifecycle.md` defines state transitions
  (open → mitigated → verified → closed) which map naturally to passes.
- The drift reconciler (`scripts/infra_drift_reconciler.py`) is exactly the
  kind of detection mechanism Pass 3 would build.
- Colony watchdogs (`colony-watchdog.timer`, `dashboard-watchdog.timer`) are
  continuous verification loops — iRCA is the same idea applied to incident
  investigation rather than steady-state monitoring.
