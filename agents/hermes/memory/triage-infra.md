# Infra/Security Workstream — Triage Plan

**Task:** T508
**Date:** 2026-02-23
**Analyst:** analyst

---

## Summary

- **Tasks triaged:** 12 (T147, T171-T173, T190, T233, T323-T324, T333, T358, T426, T431)
- **Recommend CLOSE (obsolete/superseded):** 4 tasks
- **Recommend ACTIVATE:** 4 tasks
- **Recommend BACKLOG:** 3 tasks
- **Recommend KEEP PENDING:** 1 task

---

## Context: Current System State

- **Host:** AWS sa-east-1, disk 70% used, CPU load ~2.6 (2-core), memory 32% used
- **Services running:** openclaw-chromium (active), openclaw-gateway (active), task-dashboard (active), whatsapp-personal-listener (active)
- **Cron:** All 3 jobs disabled (Daily GTD, Lembrete, WA followups). Task worker cron disabled.
- **Network:** SSH open to 0.0.0.0/0 (T323 produced a hardening plan but never applied)
- **Dashboard:** 24h SLO healthy (99.95% uptime), 7d SLO CRIT (88.9% — historical outages)

---

## Per-Task Assessment

### T147 — Stabilization: fix progress ping + host safety monitor timeouts
**Status:** blocked
**Assessment:** The progress ping (cron ef5d92b1) was extensively debugged and refactored in the T117 cycle (TASK_LOG entries 2026-02-14 20:36 through 21:32). A deterministic `progress_ping_delta.py` was created, payload was simplified, schedule was adjusted to everyMs=300000. However, all cron jobs are now disabled per cron-health.json. The original problem (consecutive timeouts) was addressed by the refactor. The parent task is stale — the work was done but T147 was never closed.
**Recommendation:** **CLOSE** — work completed during T117 stabilization cycle. Progress ping refactored to deterministic script. Cron jobs disabled is a separate operational decision, not a T147 bug.

### T333 — T147 split B: integrate + verify acceptance
**Status:** blocked
**Assessment:** Child of T147. Since T147's core work was completed during T117, this split is moot.
**Recommendation:** **CLOSE** — parent work completed, split no longer needed

### T171 — Implement code refactor (no behavior change) + keep tests green
**Status:** blocked
**Assessment:** FAO code refactor task. Low priority ("no behavior change"). The FAO codebase has moved on significantly (T100-T111, PR #7 merged, TownHall MVP shipped). A generic refactor task with no specific scope is unlikely to be picked up effectively. If refactoring is needed, it should be scoped to specific modules.
**Recommendation:** **CLOSE** — stale, unscoped. If refactoring is needed later, file a new task with specific scope.

### T172 — CI: make GitHub Actions green (submodules + deps bootstrap)
**Status:** blocked
**Assessment:** Relevant. CI being red means PRs can't be validated automatically. The task is well-scoped: fix submodule recursion, install foundry, bootstrap sx-evm deps. Agent-resolvable by a coder.
**Recommendation:** **ACTIVATE** → assign coder. No external dependency.

### T173 — Review-ready checkpoint: rerun full local tests + CI
**Status:** blocked
**Assessment:** Depends on T172 (CI green). Once CI is fixed, this is a quick verification task.
**Recommendation:** **KEEP PENDING** — activate after T172

### T190 — Network hardening: AWS SG + optional UFW plan
**Status:** blocked
**Assessment:** SSH is open to 0.0.0.0/0. This is a real security issue. T323 (split A) produced a hardening plan but it was never applied. T324 (split B) is pending for verification. The plan is ready — it needs human approval to execute (AWS SG mutation that could cause lockout).
**Recommendation:** **CLOSE T190** itself (superseded by T323/T324 split). **ACTIVATE T323** with structured blocker asking for human approval to apply the plan.

### T323 — Network hardening split A: isolate minimal reproducible unit
**Status:** blocked
**Assessment:** Plan exists at `.archive/data/network-hardening/t323-ssh-cidr-hardening-plan.md`. It's a concrete 2-step AWS CLI sequence. Needs: (1) the trusted CIDR to allow, (2) human approval to mutate the SG. This is a DECIDE blocker.
**Recommendation:** **ACTIVATE** — needs human to provide trusted CIDR and approve. File structured blocker: `TYPE: DECIDE | ASK: Approve SSH CIDR restriction plan and provide trusted CIDR | FROM: Kas | DUE: next WOR`

### T324 — Network hardening split B: integrate + verify
**Status:** pending
**Assessment:** Verification after T323 apply. Depends on T323.
**Recommendation:** **KEEP PENDING** (already is) — activate after T323

### T233 — Restore full browser control capability
**Status:** blocked
**Assessment:** Browser control (Chromium) is currently active per host health probes. The device-token mismatch issue was a specific incident. This task asks for a healthcheck + self-heal path + runbook. Still relevant — Chromium is critical for dashboard debugging and web interactions.
**Recommendation:** **ACTIVATE** → assign coder. Build healthcheck probe for Chromium device token.

### T358 — Validate concise-reply behavior over next 20 exchanges
**Status:** blocked
**Assessment:** This is a behavioral quality check for Hermes, not infrastructure. Measuring reply conciseness is nice but low priority and hard to automate. The system has moved well past this concern.
**Recommendation:** **BACKLOG** — low priority, behavioral rather than infra

### T426 — Browser relay AWS↔Mac tunnel audit + fix
**Status:** pending
**Assessment:** Validates the relay path for AWS-hosted Hermes to control Mac Chrome. This is a specific integration between AWS server and Kas's Mac. Relevant if browser control of Mac Chrome is needed. Depends on knowing whether the relay path is still configured.
**Recommendation:** **ACTIVATE** → assign coder. This is a diagnostic/audit task.

### T431 — Browser relay validation matrix (HTTP/HTTPS/forbidden)
**Status:** pending
**Assessment:** Test matrix for T426. Depends on T426.
**Recommendation:** **BACKLOG** — activate after T426 confirms relay works

---

## Epics

### Epic A: CI + Code Quality (T172 → T173)
**Priority:** MEDIUM
**Why:** CI being red means no automated PR validation. T172 is well-scoped, agent-resolvable.
**Sequence:** T172 (coder) → T173 (coder)

### Epic B: Network Hardening (T323 → T324)
**Priority:** HIGH (security)
**Why:** SSH open to 0.0.0.0/0 is a real exposure. Plan exists, needs human approval.
**Sequence:** T323 (human approval) → T324 (coder verification)

### Epic C: Browser Control (T233, T426, T431)
**Priority:** MEDIUM
**Why:** Chromium is active but lacks healthcheck/self-heal. Relay path to Mac needs validation.
**Sequence:** T233 (coder) and T426 (coder) can run in parallel. T431 after T426.

---

## Recommended Execution Order

### Wave 1 (start now)

**Track A:** CI Fix
- T172 (coder) — make CI green

**Track B:** Network Hardening (needs human)
- T323 — file structured blocker for human approval of SSH CIDR plan

**Track C:** Browser Control (parallel)
- T233 (coder) — Chromium healthcheck + self-heal
- T426 (coder) — Browser relay audit

### Wave 2 (after Wave 1)

- T173 (coder, after T172) — full test + CI checkpoint
- T324 (coder, after T323 human approval + apply)
- T431 (coder, after T426) — relay validation matrix

### Backlog

- T358 — concise-reply validation (low priority, behavioral)
- T431 — relay validation matrix (after T426)

---

## Tasks to Close

| Task | Reason |
|------|--------|
| T147 | Work completed during T117 stabilization cycle. Progress ping refactored to deterministic script. |
| T333 | Child of T147. Parent work completed, split moot. |
| T171 | Stale, unscoped FAO refactor. Codebase has moved on (PR #7 merged, TownHall shipped). |
| T190 | Superseded by T323/T324 split. Plan exists, never applied. |

---

## Tasks to Activate

| Task | Assignee | Priority | Notes |
|------|----------|----------|-------|
| T172 | coder | medium | CI green — well-scoped, no external deps |
| T233 | coder | high | Chromium healthcheck + self-heal |
| T323 | human (approval) | high | SSH CIDR restriction — plan ready, needs DECIDE approval |
| T426 | coder | high | Browser relay audit — diagnostic task |

---

## Tasks to Backlog

| Task | Reason |
|------|--------|
| T358 | Behavioral, not infra. Low priority. |
| T431 | Depends on T426. Activate after relay confirmed. |

---

## Tasks Needing Human Input

| Task | What's needed | From whom |
|------|--------------|-----------|
| T323 | Approve SSH CIDR restriction plan + provide trusted CIDR (Tailscale IP or home IP) | Kas |

---

## Dependency Graph

```
Wave 1 (parallel):
  T172 (coder) — CI green
  T323 (human approval) — SSH hardening
  T233 (coder) — Chromium healthcheck
  T426 (coder) — relay audit

Wave 2:
  T173 (after T172) — full test checkpoint
  T324 (after T323 applied) — verify hardening
  T431 (after T426) — relay validation matrix

CLOSE:
  T147 (completed in T117 cycle)
  T333 (child of T147, moot)
  T171 (stale unscoped refactor)
  T190 (superseded by T323/T324)

BACKLOG:
  T358 (behavioral)
  T431 (after T426)
```
