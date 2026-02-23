# DECISIONS.md

Durable decision log for this OpenClaw workspace.

Why: decisions buried in chat are hard to audit, replay, and keep consistent across agents/crons.

## Format (append-only)

Each entry is one block:

- **ID:** YYYY-MM-DD-XX (increment XX per day)
- **UTC time:** ISO-8601
- **Decision:** one sentence
- **Context:** 2–5 bullets (why this came up)
- **Options considered:** short list
- **Chosen option + rationale:** short
- **Implications / follow-ups:** (tasks created/updated, config changes, incidents)
- **Evidence:** links/paths/commands/run IDs

---

## Entries

<!-- append new entries below this line -->

- **ID:** 2026-02-16-01
- **UTC time:** 2026-02-16T01:42:06+00:00
- **Decision:** Introduce `DECISIONS.md` as an append-only durable decision log for this workspace.
- **Context:**
  - Decisions were getting buried in chat/task details and were hard to audit/replay.
  - Multiple crons/agents need a single place to align on durable choices.
- **Options considered:**
  - Keep decisions only in TASK_LOG/task details.
  - Add a dedicated decision log file at repo root.
- **Chosen option + rationale:**
  - Dedicated `DECISIONS.md` for quick scan + durable references; keep it append-only.
- **Implications / follow-ups:**
  - Main worker owns writes to `DECISIONS.md`.
  - Reference decision entries from TASK_LOG evidence when relevant.
- **Evidence:**
  - Files: `DECISIONS.md`, `AGENTS.md`, `HEARTBEAT.md`

