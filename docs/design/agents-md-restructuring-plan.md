# AGENTS.md Restructuring Plan

Restructure AGENTS.md from a 427-line monolithic file into a short (~80 line) table of contents that points to focused documents in `docs/ops/`.

## Why

OpenAI's harness engineering insight: **AGENTS.md should be a table of contents, not an encyclopedia.** When every agent loads AGENTS.md at boot, they pay the token cost for ALL content even though most is irrelevant to their task. A coder agent doesn't need heartbeat protocol. A heartbeat check doesn't need the library research workflow.

Current state:
- **427 lines** loaded into every agent session at boot
- ~80 lines are universally relevant (boot sequence, identity, safety, code policy)
- ~350 lines are role-specific (heartbeats, group chat etiquette, library workflow, delegation details)
- Contains **stale references**: `.taskmaster/` in directory tree (line 26), backward-compat symlinks paragraph (line 29)
- Uses `task_update.py` which writes to archived `tasks.json` (known broken — see T884)

## What Stays in AGENTS.md (~80 lines)

The boot sequence core that ALL agents need:

1. **Directory Layout** — updated, remove `.taskmaster/` and backward-compat symlinks
2. **First Run** — keep as-is (4 lines)
3. **Session Identity** — keep as-is (6 lines)
4. **Every Session** — keep as-is (8 lines)
5. **Sub-Agent Tasks** — SHORTENED to 10 lines. Remove `task_update.py` examples, replace with MCP tool references: `complete_task`, `block_task`, `submit_for_review`
6. **Memory** — SHORTENED to 5 lines: "You wake up fresh. Daily notes in `agents/{you}/memory/`. Long-term in MEMORY.md. See [Memory Guidelines](docs/ops/agent-memory-guidelines.md)."
7. **Safety** — keep as-is (8 lines)
8. **External vs Internal** — keep as-is (7 lines)
9. **Code Policy** — NEW 5-line section pointing to `docs/policy/no-legacy-code.md`
10. **Pointers** — NEW section with links to the focused docs:

```markdown
## Focused Guides

Load only what your task requires:

| Guide | When to load |
|-------|-------------|
| [Task Lifecycle](docs/ops/agent-task-lifecycle.md) | Working on a tracked task (T-number in your prompt) |
| [Delegation](docs/ops/agent-delegation.md) | Creating tasks for other agents |
| [Incident Reporting](docs/ops/agent-incident-reporting.md) | Reporting errors, unexpected behavior, security concerns |
| [Memory Guidelines](docs/ops/agent-memory-guidelines.md) | Main session, memory maintenance, heartbeat memory review |
| [Heartbeat Protocol](docs/ops/agent-heartbeat-protocol.md) | Hermes main session (heartbeat responder) |
| [Group Chat Guidelines](docs/ops/agent-group-chat.md) | Participating in Telegram/Discord group chats |
| [Library Research](docs/ops/agent-library-research.md) | Book search, download, deep reading, extraction |
| [Platform Formatting](docs/ops/agent-platform-formatting.md) | Sending messages on Discord, WhatsApp, Telegram |
```

## What Moves to Focused Docs (7 new files)

### 1. `docs/ops/agent-task-lifecycle.md` (~40 lines)

Source: Lines 54-95 (Sub-Agent Tasks section)

Content:
- When you finish: use `submit_for_review` MCP tool (replace `task_update.py --status review`)
- When stuck: use `block_task` MCP tool (replace `task_update.py --status blocked`)
- Checking status: `tasks.py --task-id <N>` or taskcore API
- Evidence requirements (what to include in review submissions)

**Key change:** Replace all `task_update.py` references with MCP tool equivalents (`complete_task`, `submit_for_review`, `block_task`). The `task_update.py` script writes to the archived `tasks.json` and does NOT call taskcore — it's broken. This restructuring fixes the stale instructions.

### 2. `docs/ops/agent-delegation.md` (~40 lines)

Source: Lines 326-372 (Delegation section)

Content:
- MCP `delegate` tool (preferred path)
- CLI `scripts/delegate.py` fallback
- Field reference table (title, task, assignee, reviewer, consulted, priority)
- When to delegate vs do it yourself

No content changes needed — this section is accurate and routes through taskcore correctly.

### 3. `docs/ops/agent-incident-reporting.md` (~30 lines)

Source: Lines 293-324 (Incident Reporting section)

Content:
- When to report (error list)
- MCP `report_incident` tool
- CLI `scripts/incident.py` fallback
- Severity levels

**Overlap check:** `docs/ops/incident-lifecycle.md` exists but covers the incident data flow (JSONL → ingest → SQLite → dashboard), not agent instructions. No conflict.

### 4. `docs/ops/agent-memory-guidelines.md` (~50 lines)

Source: Lines 97-124 + 275-284 (Memory section + Memory Maintenance subsection)

Content:
- Daily notes vs long-term MEMORY.md
- Security: MEMORY.md only in main session
- Write it down — no mental notes
- Memory maintenance workflow (during heartbeats)
- How to curate: raw daily notes → distilled MEMORY.md

### 5. `docs/ops/agent-heartbeat-protocol.md` (~80 lines)

Source: Lines 206-287 (Heartbeats section)

Content:
- Default heartbeat prompt
- HEARTBEAT.md editing
- Heartbeat vs cron decision matrix
- Things to check (email, calendar, mentions, weather)
- heartbeat-state.json tracking
- When to reach out vs stay quiet
- Proactive work you can do without asking
- Memory maintenance during heartbeats (cross-reference to memory-guidelines)

**Only loaded by:** Hermes main session (the heartbeat responder). No other agent needs this.

### 6. `docs/ops/agent-group-chat.md` (~50 lines)

Source: Lines 147-193 (Group Chats + Know When to Speak + React Like a Human sections)

Content:
- You're a participant, not a proxy
- When to speak vs stay silent (HEARTBEAT_OK)
- The human rule
- Avoid the triple-tap
- Emoji reactions guide
- Participate, don't dominate

**Only loaded by:** Agents participating in group chats (Hermes, CEO bot).

### 7. `docs/ops/agent-library-research.md` (~55 lines)

Source: Lines 374-427 (Library section)

Content:
- Quick reference (search, download, list, research, mind)
- Deep reading workflow (5 steps)
- Key files (catalog.db, books/, extractions/, atoms.yaml, library_mind.md)
- Library mind usage

**Only loaded by:** Agents doing book research. Rarely needed.

## Stale Content to Fix

| Issue | Location | Fix |
|-------|----------|-----|
| `.taskmaster/` in directory tree | Line 26 | Remove — `.taskmaster/` is archived |
| Backward-compat symlinks paragraph | Line 29 | Remove — symlinks are dead weight, not a feature |
| `task_update.py` for status changes | Lines 62-76 | Replace with MCP tools (`submit_for_review`, `block_task`) |
| `tasks.py --task-id` for checking | Line 85 | Keep as read-only query, but add taskcore API alternative |
| Tools section mentions `sag` | Lines 196-199 | Move to platform-formatting doc or remove if sag is unused |
| Emoji usage in headers | Throughout | Remove emojis from section headers (keep content professional) |

## Existing docs/ops/ Overlap Check

Scanned all 90+ files in `docs/ops/`. Potential overlaps:

| Existing file | Overlap | Resolution |
|---------------|---------|------------|
| `docs/ops/incident-lifecycle.md` | Incident data flow, not agent instructions | No conflict — different audience |
| `docs/ops/controls-without-spamming-runbook.md` | Message frequency guidance | Cross-reference from group-chat doc |
| `docs/ops/clawbots-anti-loop-policy.md` | Agent behavior policy | Cross-reference from task-lifecycle doc |
| `docs/ops/clawbots-handoff-contract.md` | Agent task handoff | Merge relevant content into task-lifecycle doc |
| `docs/ops/dependency-escalation-protocol.md` | Escalation paths | Cross-reference from incident-reporting doc |
| `docs/ops/task-state-contract.md` | Task status definitions | Cross-reference from task-lifecycle doc |

No files need to be deleted or merged — the new agent-focused docs are instructions ("how to behave"), while existing docs are reference material ("how the system works").

## How Agents Load the Right Doc

The pointer table in AGENTS.md tells agents which doc to load based on their context:

1. **All agents** load AGENTS.md (~80 lines) — universal boot
2. **Task workers** (spawned with T-number) additionally load `agent-task-lifecycle.md`
3. **Hermes main session** additionally loads `agent-heartbeat-protocol.md`, `agent-memory-guidelines.md`, `agent-group-chat.md`
4. **Delegation scenarios** — agent loads `agent-delegation.md` when it needs to create sub-tasks
5. **Library research** — agent loads `agent-library-research.md` only when doing book work

This is agent-driven, not system-driven. The AGENTS.md table tells each agent what's available. Smart agents load only what they need. This matches OpenAI's pattern: "the table of contents is always loaded; the chapters are loaded on demand."

## Implementation Steps

### Step 1: Create the 7 focused docs

Extract content from AGENTS.md into the 7 new files. Port verbatim first, then fix stale references (task_update.py → MCP tools, remove .taskmaster references).

Files to create:
- `docs/ops/agent-task-lifecycle.md`
- `docs/ops/agent-delegation.md`
- `docs/ops/agent-incident-reporting.md`
- `docs/ops/agent-memory-guidelines.md`
- `docs/ops/agent-heartbeat-protocol.md`
- `docs/ops/agent-group-chat.md`
- `docs/ops/agent-library-research.md`

Optional (small, can inline):
- `docs/ops/agent-platform-formatting.md`

### Step 2: Rewrite AGENTS.md

Replace the 427-line file with the ~80-line table-of-contents version. Include:
- Updated directory layout (no .taskmaster, no symlinks paragraph)
- Boot sequence (first run, session identity, every session)
- Shortened sub-agent tasks (MCP tools, not task_update.py)
- Shortened memory (pointer to full guide)
- Safety (unchanged)
- External vs Internal (unchanged)
- Code policy reference (new)
- Pointer table to focused docs

### Step 3: Update cross-references

Search for files that reference AGENTS.md sections by anchor or content:
- CLAUDE.md files may reference AGENTS.md sections
- Agent SOUL.md files may reference specific AGENTS.md instructions
- Scripts that mention AGENTS.md

### Step 4: Verify agent boot

Test that an agent spawned with a task prompt can:
1. Read the new short AGENTS.md
2. Follow the pointer to load task-lifecycle.md
3. Find correct MCP tool instructions
4. Complete its work

## What This Does NOT Change

- Agent SOUL.md files — untouched
- Agent MEMORY.md files — untouched
- Agent identity system — untouched
- MCP tool definitions (`.mcp.json`, `openclaw-mcp-server.mjs`) — untouched
- Taskcore API or dispatcher — untouched
- Daily notes format — untouched

## Token Savings Estimate

| Scenario | Before | After | Savings |
|----------|--------|-------|---------|
| Coder agent (task work) | ~427 lines | ~80 + ~40 (task-lifecycle) = ~120 lines | **72%** |
| Hermes heartbeat | ~427 lines | ~80 + ~80 (heartbeat) = ~160 lines | **63%** |
| Hermes main session | ~427 lines | ~80 + ~50 (memory) + ~50 (group-chat) = ~180 lines | **58%** |
| Library research | ~427 lines | ~80 + ~55 (library) = ~135 lines | **68%** |

Every agent saves at least 58% of boot token cost. Task workers save 72%.

## Risk

**Low.** This is a content reorganization — no code changes, no API changes, no service restarts.

**Rollback:** `git checkout AGENTS.md` restores the monolithic version. The new docs/ops/ files are additive and harmless.

**Agent confusion risk:** Agents that cached the old AGENTS.md layout in their MEMORY.md or CLAUDE.md auto-memory may reference moved sections. Mitigated by step 3 (cross-reference update) and by keeping the pointer table clear.
