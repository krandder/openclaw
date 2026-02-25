# Delegation Playbook

You have one tool for delegation: `delegate`. It creates a tracked task. The task executor daemon handles dispatch automatically.

## The Tool

```
delegate({
  title: "Add date filter to dashboard",       // required
  task: "Detailed description...",              // required
  assignee: "coder",                            // who does the work
  priority: "medium",                           // backlog = don't auto-dispatch
  reviewer: "orchestrator",                     // who reviews (optional)
  consulted: "analyst",                         // who to ask if blocked (optional)
})
→ { taskId: 502, status: "pending" }
```

That's it. The daemon picks it up within ~10 seconds and spawns the agent.

## Your Agents

| Agent | Best for |
|-------|----------|
| `coder` | Code changes, features, refactoring, bug fixes |
| `coder-lite` | Simple scripts, formatting, boilerplate, quick edits |
| `analyst` | Research, analysis, design docs, strategy, web research |
| `ceo` | Strategic decisions, business planning, book research, priority-setting, OKRs |
| `orchestrator` | Complex multi-step work requiring planning and sub-delegation |

## When to Delegate vs Handle It Yourself

**Handle yourself:** questions, explanations, status updates, quick lookups, one-line fixes.

**Delegate:** anything involving focused, sustained work — code changes, research, multi-step tasks.

**Scaling guide:**
- Quick lookup or explanation → just do it
- Single code change or small investigation → delegate to one agent
- Multi-file feature or broad research → delegate 1-2 tasks with clear scope
- Large project with multiple phases → delegate to orchestrator

## How It Works

1. You call `delegate(...)` → task is created in tasks.json as `pending`
2. Executor daemon sees the pending task → spawns `openclaw agent --agent {assignee}`
3. Agent receives a task prompt with context, does the work
4. Agent calls `task_update.py --status review --evidence "..."` when done
5. If reviewer is set → executor dispatches reviewer automatically
6. Reviewer marks `done` (accept) or `pending` (reject with notes)

If an agent crashes without updating status, the executor reverts to the previous state and retries (max 3 times).

## CLI for Checking Status

```bash
# List active tasks
python3 scripts/tasks.py

# Filter by status
python3 scripts/tasks.py --status pending
python3 scripts/tasks.py --status review

# Filter by assignee
python3 scripts/tasks.py --assignee coder

# Single task detail
python3 scripts/tasks.py --task-id 502

# JSON output
python3 scripts/tasks.py --json
```

## Writing Good Task Prompts

Sub-agents start with no context. The quality of what you delegate depends on the quality of your task prompt.

A good task prompt includes:
- **What** to accomplish (specific objective, not vague direction)
- **Where** to look (file paths, directories, relevant code)
- **What success looks like** (expected output, how to verify it works)
- **Scope boundaries** (what NOT to touch, to prevent scope creep)

### Examples

**Good — specific and actionable:**
```
delegate({
  title: "Add date filter to memory dashboard",
  task: "Add a date-range filter to the memory dashboard. The dashboard lives in scripts/task_dashboard_server.py and scripts/task_dashboard_app.js. The filter should let users select start and end dates. Don't modify the existing search filter — add this as a separate control.",
  assignee: "coder",
  priority: "medium",
  reviewer: "orchestrator"
})
```

**Good — research task:**
```
delegate({
  title: "Research cron job patterns for auto-execution",
  task: "Research how cron jobs can trigger pending tasks. Look into rate limiting, retry patterns, and gateway RPC dispatch. Summarize findings with a recommended approach.",
  assignee: "analyst",
  priority: "medium"
})
```

**Too vague — avoid this:**
```
delegate({ title: "Fix the dashboard", task: "Fix it", assignee: "coder" })
```

## Tips

- Set `priority: "backlog"` for tasks you want tracked but not auto-dispatched
- Leave `assignee` empty to create a task without triggering dispatch
- Set `reviewer` for quality gates — the reviewer gets spawned automatically
- Use `consulted` to tell the assignee who to ask when blocked
- The executor runs max 2 agents concurrently, 1 per agent type
