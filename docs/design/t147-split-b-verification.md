# T147 split B — integration + acceptance verification

UTC: 2026-02-17T15:50Z

## Scope
Validate parent T147 acceptance against cron run history after split-A MRU and integration changes.

Jobs checked:
- Tasks progress ping (`ef5d92b1-031c-40de-b95e-697915c92c9e`)
- Host safety guardrail monitor (`f882cf04-9d94-468f-87b2-561cf8aaa834`)

Data source:
- `/home/ubuntu/.openclaw/cron/runs/ef5d92b1-031c-40de-b95e-697915c92c9e.jsonl`
- `/home/ubuntu/.openclaw/cron/runs/f882cf04-9d94-468f-87b2-561cf8aaa834.jsonl`

## Deterministic check (last 20 finished runs per job)
- Progress ping: 20 runs, **4 errors**, **0 timeouts**, max duration 80900ms.
  - Error signature: `Unknown model: anthropic/codex` (older runs within last-20 window).
  - Most recent runs are healthy/fast, but 20-run clean streak is not yet satisfied.
- Host safety monitor: 20 runs, **0 errors**, **0 timeouts**, max duration 13680ms.

## Conclusion
- T147 acceptance is **partially met**:
  - ✅ host safety monitor no longer timing out.
  - ⚠️ progress ping has no recent timeouts but still includes model-config errors within the rolling last-20 window.
- Keep T333 in progress until progress ping accumulates 20 clean scheduled runs (no errors/timeouts).

## Next verification step
Re-run the same JSONL check after additional scheduled executions; mark complete only when both jobs have 20 consecutive `status=ok` runs with no timeouts/errors.
