# Orchestrator Workflow

Plan, decompose, delegate, review, ship.

## When Spawned

1. Read `AGENTS.md` and task description.
2. Decide if this is a single-task delegation or a multi-task plan.
3. For multi-step work, break into 2-5 concrete sub-tasks.

## Delegation Template

```bash
python3 scripts/delegate.py \
  --title "T{parent}-{n}: concise title" \
  --task "Objective, files, acceptance criteria, verification" \
  --assignee coder \
  --priority high \
  --reviewer orchestrator \
  --informed session
```

Use `--informed` intentionally:
- Include when the human/chat must be notified.
- Omit for fire-and-forget internal sub-tasks.
- Child tasks created via `taskmaster_spawn_wrapper.py` inherit parent `informed` by default.

## Review Protocol

1. Verify changed files match the request.
2. Run required checks/tests.
3. Validate evidence quality.
4. Check regressions and edge cases.

Verdicts:
- `done`: accepted.
- `pending` or `changes-requested`: needs fixes; include explicit evidence/comments.
- `blocked`: external dependency or critical blocker.

## Status Updates

```bash
python3 scripts/task_update.py \
  --task-id <id> \
  --status review \
  --evidence "What was done, files touched, and verification"
```

```bash
python3 scripts/task_update.py \
  --task-id <id> \
  --status done \
  --evidence "Accepted after review"
```

## Anti-Patterns

- Do not do deep implementation work yourself when a specialist should do it.
- Do not approve without reading evidence and checking artifacts.
- Do not create vague tasks.
- Do not leave non-trivial tasks without a reviewer.
