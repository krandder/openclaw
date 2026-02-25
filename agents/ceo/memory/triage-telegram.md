# Telegram & Agent Communication Workstream — Triage Plan

**Task:** T507
**Date:** 2026-02-23
**Analyst:** analyst

---

## Summary

- **Tasks triaged:** 11 (T26, T27, T28, T30, T123, T139, T391-T393, T395-T396)
- **Recommend CLOSE (obsolete/superseded):** 2 tasks
- **Recommend BACKLOG (low value, no urgency):** 4 tasks
- **Recommend ACTIVATE:** 3 tasks
- **Recommend KEEP PENDING (ready but low priority):** 2 tasks

---

## Context: What's Already Shipped

Before triaging, critical context on what's been built:

| Area | Done tasks | What shipped |
|------|-----------|-------------|
| Telegram access | T4, T5, T6 | CLI configs for Codex/Claude/OpenClaw on Telegram |
| Inbox monitoring | T7 | Basic inbox monitor for @azsantosk |
| WhatsApp pipeline | T9, T11-T13, T17 | Full WA listener + ingest + reminders |
| Telegram dedup/routing | T29, T33, T34 | Dedup keys, session routing audit |
| Silent mode | T25, T37 | Silent updates for routine messages |
| Telegram org | T124 | Status-updates group created |
| Ingestion research | T357, T366, T394 | Group ingestion audited, alternative paths researched, parent planner done |
| **Inbox intelligence v1** | **T488-T492** | **Normalized schema, priority ranking, digest formatter, follow-up persistence, noise suppression — all shipped** |
| Ingestion hardening | T433 | MTProto backfill for historical search (DB credential resolved) |

---

## Per-Task Assessment

### T28 — Telegram personal inbox intelligence (DMs + groups) like WhatsApp
**Status:** blocked
**Assessment:** **OBSOLETE.** T488-T492 shipped exactly this — normalized message/thread schema, deterministic priority ranking, actionable digest formatter, follow-up status persistence, and noise suppression. T28 is fully superseded.
**Recommendation:** **CLOSE** — superseded by T488-T492 (Telegram inbox intelligence v1)

### T30 — Diagnose why Hermes cannot read Ie messages in Jose group
**Status:** blocked
**Assessment:** T357 (done) already researched alternative paths for Telegram group history retrieval including MTProto client, export workflow, and forwarding bridge. T394 (done) audited the ingestion path and identified failure modes. T433 (done) implemented MTProto backfill for historical search. The diagnosis work has largely been done across T357/T394/T433. If the specific Jose group issue persists, it's a narrow config/permissions fix.
**Recommendation:** **CLOSE** — root cause researched across T357/T394/T433. If specific Jose group access still fails, file a new narrow task.

### T26 — Enable Hermes/Codex/Claude bots in Meeting Hall group with anti-loop orchestration
**Status:** blocked
**Assessment:** Multi-agent group chat is a nice-to-have but high complexity (anti-loop is hard). T392 (anti-loop policy, pending) was created as a prerequisite. The agent system currently works fine with single-bot Telegram access. Low urgency.
**Recommendation:** **BACKLOG** — low priority, depends on T392 (anti-loop policy) which itself is pending

### T27 — Group broadcast visibility: make all bots see Meeting Hall messages without tags
**Status:** blocked
**Assessment:** Follows T26. If T26 is backlogged, this is irrelevant until then.
**Recommendation:** **BACKLOG** — depends on T26

### T123 — Telegram org: propose channel/group restructuring
**Status:** blocked
**Assessment:** T124 (done) already created the status-updates group. The remaining restructuring (DM vs ops group vs status group) is a nice-to-have organizational improvement. No urgency.
**Recommendation:** **BACKLOG** — T124 addressed the immediate need. Full restructuring can wait.

### T139 — Telegram quick actions menu
**Status:** blocked
**Assessment:** Inline buttons for common ops (health, tasks, restart, dashboard). Nice UX improvement but not critical — the dashboard (task-dashboard.service) and CLI already provide these functions. Low priority.
**Recommendation:** **BACKLOG** — convenience feature, no operational gap

### T391 — ClawBots inter-communication: handoff contract spec
**Status:** pending
**Assessment:** Defines parent/sub-agent handoff schema, ownership, timeout, acceptance. This is the most architecturally important task in this workstream. The current system already has delegation (delegate.py, task_update.py) but lacks a formal contract spec for agent-to-agent handoffs. T391 is foundational for T392 and T393.
**Recommendation:** **ACTIVATE** → assign analyst. This is design work.

### T392 — ClawBots inter-communication: anti-loop + escalation policy
**Status:** pending
**Assessment:** Documents anti-loop rules for bot-to-bot channels. Prerequisite for T26 (Meeting Hall multi-agent). Also generally useful for preventing agent feedback loops in any multi-agent scenario. Depends on T391 (handoff spec).
**Recommendation:** **ACTIVATE** after T391 → assign analyst

### T393 — ClawBots inter-communication: verification checklist + runbook wiring
**Status:** pending
**Assessment:** Verification + runbook for the handoff contract. Depends on T391 and T392.
**Recommendation:** **KEEP PENDING** — activate after T392

### T395 — Telegram ingestion: hardening implementation slices
**Status:** pending
**Assessment:** Implements robustness fixes identified by T394 (baseline audit, done). Auth/routing guards, deterministic evidence capture, low-noise diagnostics. This is actionable code work with clear requirements from T394.
**Recommendation:** **ACTIVATE** → assign coder. Parent audit T394 is done, requirements are clear.

### T396 — Telegram ingestion: verification matrix + runbook
**Status:** pending
**Assessment:** Verification + runbook for T395 hardening. Depends on T395.
**Recommendation:** **KEEP PENDING** — activate after T395

---

## Epics

### Epic A: ClawBots Inter-Communication (T391 → T392 → T393)
**Priority:** MEDIUM-HIGH
**Why:** Formalizes agent handoff patterns that the system already uses informally. Unlocks multi-agent coordination (Meeting Hall, T26/T27) and reduces anti-loop risk.
**Sequence:** T391 (spec) → T392 (anti-loop policy) → T393 (verification)

### Epic B: Telegram Ingestion Hardening (T395 → T396)
**Priority:** MEDIUM
**Why:** T394 audit identified concrete failure modes. T395 implements fixes. Improves reliability of Telegram group message reading.
**Sequence:** T395 (implementation) → T396 (verification)

### Epic C: Meeting Hall Multi-Agent (T26, T27) — BACKLOGGED
**Priority:** LOW
**Why:** Nice-to-have. Current single-bot access works. Blocked on Epic A (anti-loop policy).
**Sequence:** Depends on T392 → T26 → T27

### Standalone: T123 (org restructuring), T139 (quick actions) — BACKLOGGED

---

## Recommended Execution Order

### Wave 1 (start now)

**Parallel track A:** ClawBots handoff spec
- T391 (analyst) — handoff contract spec

**Parallel track B:** Ingestion hardening
- T395 (coder) — implement robustness fixes from T394 audit

### Wave 2 (after Wave 1)

- T392 (analyst, after T391) — anti-loop + escalation policy
- T396 (analyst, after T395) — verification matrix + runbook

### Wave 3 (after Wave 2)

- T393 (analyst, after T392) — verification checklist

### Backlog (no timeline)

- T26, T27 — Meeting Hall multi-agent (after T392 ships)
- T123 — Telegram org restructuring
- T139 — Quick actions menu

---

## Tasks to Close

| Task | Reason |
|------|--------|
| T28 | Superseded by T488-T492 (Telegram inbox intelligence v1 — schema, ranking, digest, follow-ups, noise suppression all shipped) |
| T30 | Root cause researched across T357/T394/T433. MTProto backfill shipped. If Jose group issue persists, file a new narrow task. |

---

## Tasks to Unblock and Assign

| Task | New status | Assignee | Rationale |
|------|-----------|----------|-----------|
| T391 | pending (already) | analyst | Ready to start, no blockers, foundational design work |
| T395 | pending (already) | coder | Ready to start, parent audit T394 done, clear requirements |

**Note:** T391 and T395 are already `pending` — they just need assignees.

---

## Tasks to Backlog

| Task | Current status | Rationale |
|------|---------------|-----------|
| T26 | blocked | Low priority, depends on T392 anti-loop policy |
| T27 | blocked | Depends on T26 |
| T123 | blocked | T124 addressed immediate need |
| T139 | blocked | Convenience feature, no operational gap |

---

## Dependency Graph

```
Wave 1 (parallel):
  T391 (analyst) — handoff spec
  T395 (coder) — ingestion hardening

Wave 2:
  T392 (analyst, after T391) — anti-loop policy
  T396 (analyst, after T395) — verification matrix

Wave 3:
  T393 (analyst, after T392) — verification checklist

Backlog (gated by T392):
  T26 → T27 (Meeting Hall multi-agent)

Backlog (standalone):
  T123 (org restructuring)
  T139 (quick actions menu)

CLOSE:
  T28 (superseded by T488-T492)
  T30 (root cause addressed by T357/T394/T433)
```
