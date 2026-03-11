# Fleet

Autonomous agent team workspace. Houses agent state, team coordination, infrastructure, and operational history for a multi-agent system running on a dedicated host (`claw`).

Related: [`futarchy-fi/agents`](https://github.com/futarchy-fi/agents) — public patterns and architecture docs.

## Directory Layout

```
fleet/
├── AGENTS.md                 # Boot sequence — read by every agent on session start
├── SOUL.md                   # Shared personality base (Codex identity)
│
├── agents/                   # Per-agent state
│   ├── {name}/
│   │   ├── IDENTITY.md       # Who this agent is, its role and scope
│   │   ├── MEMORY.md         # Long-term curated memory (hermes only, for now)
│   │   ├── memory/           # Daily notes, sqlite, continuity files
│   │   ├── agent/            # Auth configs (auth.json, auth-profiles.json symlink)
│   │   ├── brain/            # Future: per-goal JSON state (D2)
│   │   └── sessions/         # Conversation logs (.jsonl)
│   └── (hermes, orchestrator, coder, coder-lite, analyst, main)
│
├── team/                     # Team coordination state
│   ├── DELEGATION.md         # How to delegate tasks
│   ├── ORCHESTRATOR.md       # Orchestrator workflow template
│   ├── DECISIONS.md          # Locked architectural decisions
│   ├── TASKS.md              # Current task list
│   ├── TASK_LOG.md           # Historical task execution log
│   ├── 5WHY.md               # Incident root-cause analysis
│   ├── TOOLS.md              # Local environment notes
│   ├── BOTS_README.md        # Multi-bot architecture overview
│   └── memory/               # Team-wide state (registries, snapshots, steward memories)
│
├── docs/                     # Documentation
│   ├── strategy/             # Vision & long-term direction
│   ├── brainstorm/           # Futarchic governance design (00-09 series)
│   ├── design/               # Design notes and iteration logs
│   └── ops/                  # Operational runbooks, dashboards, incident response
│
├── infra/                    # Server infrastructure (reproducible host setup)
│   ├── host/                 # Tracked configs: systemd units, timers, setup script
│   │   ├── systemd/          # .service and .timer unit files
│   │   └── setup.sh          # Idempotent server provisioning
│   └── secrets/              # git-crypt encrypted: identity, devices, credentials
│
├── scripts/                  # Core executables (task mgmt, dashboard, MCP server)
├── .taskmaster/              # Task state & executor config (tasks.json)
├── cron/                     # Scheduled job definitions (jobs.json)
├── skills/                   # Reusable skill modules
├── apps/                     # Web applications (snapshot-admin, signer dashboard)
├── tests/                    # Python test suite
├── data/                     # Runtime operational data (host-health, dashboard state)
├── canvas/                   # HTML canvas
├── shared-memory/            # Cross-agent conversation context
├── delivery-queue/           # Message delivery queue
└── .archive/                 # Historical snapshots and archived configs
```

## Agents

| Agent | Role | Best For |
|-------|------|----------|
| **hermes** | Chat agent / messenger | Conversations, routing, quick lookups |
| **orchestrator** | Staff engineer | Complex multi-step planning, sub-delegation |
| **coder** | Senior engineer | Code changes, features, bug fixes, reviews |
| **coder-lite** | Junior engineer | Simple scripts, formatting, boilerplate |
| **analyst** | Research analyst | Research, analysis, design docs, strategy |
| **main** | Direct human interface | Primary Kas interaction, memory maintenance |

## Server Infrastructure

The `claw` host runs these services (see `infra/host/` for unit files):

- **OpenClaw Gateway** — API runtime (port 18789)
- **Headless Chromium** — browser automation (port 18801)
- **Task Dashboard** — ops UI over Tailscale (port 3000)
- **Telegram Bots** — fallback chat access (codex + claude)
- **WhatsApp Listener** — personal inbox bridge
- **Monitoring Timers** — gateway watchdog, dashboard watchdog, housekeeping, health probes

## Backward Compatibility

Root-level symlinks exist for files that agents reference via AGENTS.md boot sequence:
`IDENTITY.md`, `MEMORY.md`, `HEARTBEAT.md`, `USER.md`, `DELEGATION.md`, `TASKS.md`, `TASK_LOG.md`, `TOOLS.md`, `5WHY.md`, `memory/`

These will be removed once all agent workflows are updated to use `agents/{name}/` and `team/` paths directly.

## Phases

- **Phase 1** (this PR): Agent state + team docs + infra configs. Scripts and .taskmaster stay in place.
- **Phase 2**: Move `scripts/` → `infra/`, `.taskmaster/` → `infra/taskmaster/`, `shared-memory/` + `delivery-queue/` + `cron/` → `team/`. Remove root symlinks.
