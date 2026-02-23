# CEO weekly operating rhythm (Futarchy Labs)

Goal: keep shipping + learning velocity high without turning comms into noise.

## Principles
- **One written weekly update** (async) + **one decision slot** (sync) + **one metrics glance** (fast).
- Prefer **small, verifiable deliverables** over broad intentions.
- Tie everything back to **Taskmaster** (what changed, what’s next, what’s blocked).

---

## Weekly cadence (UTC)

### Monday — Planning + alignment (30–45 min)
**Inputs:** Taskmaster board, last week’s update, top blockers/incidents (5WHY).
- Pick 1–3 **weekly objectives** (WOs) with explicit acceptance criteria.
- Confirm owners + risk notes.
- Create/refresh Taskmaster tasks for each WO (or ensure they exist).

### Tue/Thu — Shipping check (15 min async)
- Scan Taskmaster for:
  - in-progress tasks with no recent log evidence
  - blocked tasks missing explicit dependency
  - anything stuck/spinning (policy: split or block)
- Post a short checkpoint comment (or TASK_LOG evidence line if work happened).

### Wednesday — Decision slot (30 min)
A single call/slot reserved for decisions that unblock shipping.
- Agenda = **decision log items only** (see template below).
- Anything not a decision becomes a task.

### Friday — Weekly update + retro (30 min)
- Write weekly update using template below.
- Do a 10-minute retro:
  - What created leverage?
  - What caused churn/noise?
  - Which control/runbook needs improvement?

---

## Metrics to glance (5 minutes)
Pick a small set; keep it boring.

### Product/eng
- PRs merged / week
- Deploys / week (if applicable)
- Incidents opened/closed (5WHY)

### Ops reliability (for Hermes/OpenClaw)
- Cron: timeouts this week
- Message noise: duplicates / missed updates
- Host safety: any safe-mode activations

### Biz
- New conversations started
- Partnerships progressed (stage movement)

---

## Templates

### 1) Weekly update (send to stakeholders)
**Week of:** YYYY-MM-DD

**Top wins (max 3)**
- …

**What shipped (evidence)**
- [T###] … (link/log/PR)

**What we learned**
- …

**Current risks**
- …

**Next week objectives**
- WO1: … (acceptance: …)
- WO2: …

**Asks / dependencies (max 3, concrete)**
- …

### 2) Decision log item (for Wednesday slot)
- **Decision:** …
- **Options considered:** …
- **Chosen because:** …
- **Owner:** …
- **Revisit by:** …

### 3) Weekly objectives (WO) as Taskmaster tasks
For each WO, create a Taskmaster task with:
- Title: `WO YYYY-W## — <objective>`
- Description:
  - Objective statement
  - Acceptance criteria (verifiable)
  - Owner
  - Dependencies
  - Evidence plan (what will be logged)

---

## How to integrate with Taskmaster (practical)
- Maintain a **single “Weekly Objectives” task** for the current week, with subtasks = WOs.
- Log evidence in **TASK_LOG.md** whenever something moves state.
- If a WO is blocked, create a dedicated blocked task capturing the dependency and link it.

(If/when we add recurring tasks support, we can automate creation of the weekly objectives scaffold.)
