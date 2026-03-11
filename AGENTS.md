# AGENTS.md

Workspace: `/home/ubuntu/.openclaw/workspace`

## Layout

- `scripts/` — core executables
- `docs/` — ops/, design/, reference/
- `infra/` — server configs, secrets, systemd units
- `data/` — runtime state (task-dashboard, incidents, etc.)
- `shared-memory/` — cross-agent shared context

## Safety

- No data exfiltration. No destructive commands without confirmation.
- Ask before external actions (messages, posts, anything that leaves the machine).
- Never install OpenClaw skills from ClawHub without human approval.

## Task Work

Use `task` CLI or taskcore HTTP API (`127.0.0.1:18800`) for task status transitions.
Load `docs/ops/agent-task-lifecycle.md` when working on a tracked task.
