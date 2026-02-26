# Delegation Playbook

Use `delegate` to create tracked work. The executor dispatches assigned tasks automatically.

## Delegate Tool

```js
delegate({
  title: "Add date filter to dashboard",      // required
  task: "Detailed description...",             // required
  assignee: "coder",                           // who does the work
  priority: "medium",                          // backlog = tracked only
  reviewer: "orchestrator",                    // optional quality gate
  consulted: "analyst",                        // optional blocker helper
  informed: ["session"],                       // optional completion notifications
})
```

`informed` is optional and should be intentional:
- Include `informed` when you need a callback to a human/chat on `review`, `blocked`, or `done`.
- Omit `informed` for fire-and-forget delegations.
- Use `none`/`off` for explicit fire-and-forget when defaults are configured.

Accepted informed targets:
- `telegram:<chatId>`
- `telegram:<accountId>:<chatId>`
- `session` (resolves from current `OPENCLAW_SESSION_KEY`/`SESSION_KEY`)

## Workflow

1. Create task with `delegate(...)` (or `python3 scripts/delegate.py ...`).
2. Task is persisted as `pending` in `.taskmaster/tasks/tasks.json`.
3. Executor dispatches assignee.
4. Assignee updates with `task_update.py`.
5. Reviewer is auto-dispatched on `review` when set.
6. If `informed` is set, `task_update.py` sends notification on `review`, `blocked`, `done`.

## CLI Examples

```bash
python3 scripts/delegate.py \
  --title "Investigate timeout in task picker" \
  --task "Check scripts/task-executor.mjs and task picker flow; provide root cause and fix." \
  --assignee orchestrator \
  --priority high \
  --reviewer hermes \
  --informed session
```

```bash
# explicit fire-and-forget
python3 scripts/delegate.py \
  --title "Cleanup stale temp files" \
  --task "Remove stale files under data/tmp and report what was removed." \
  --assignee coder-lite \
  --priority low \
  --informed none
```

## Prompt Quality

Sub-agents start with almost no context. Every task prompt should include:
- Objective.
- File paths/modules to inspect.
- Acceptance criteria and verification steps.
- Scope boundaries.

## Tips

- Use `priority: "backlog"` for tracked-but-not-dispatched tasks.
- Leave `assignee` empty when you only want to register a task.
- Always set a reviewer for non-trivial implementation work.
- Set `informed` only when someone must be actively notified.
