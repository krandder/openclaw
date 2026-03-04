# T755 — Dispatch gating / allocation health system design

## Owner / reviewer intent
- **Planning owner:** kelvin (human design input required)
- **Scope:** decide and design a deterministic gate that controls whether new tasks are dispatched.
- **Goal:** prevent runaway dispatch when budget/capacity/provider health is insufficient.

---

## 1) Problem statement

Today there is partial plumbing, but no complete gate:
- `task-executor.mjs` has `evaluateAllocationGate(...)`, reading `data/task-dashboard/model_health.json`.
- `watchdog.sh` previously expected allocation decision from `/api/models` (now explicitly marked “not yet implemented”).
- Dashboard has model status views, but no dedicated dispatch-gate surface.

Result: dispatch control is fragmented and non-authoritative.

---

## 2) Design goals (and non-goals)

### Goals
1. **Single gate decision** used by dispatcher before every new dispatch.
2. **Multi-signal policy**: budget, capacity, provider health, rate-limit pressure.
3. **Predictable states**: open / degraded / closed (not ad-hoc booleans).
4. **Operator visibility** in watchdog + dashboard.
5. **Fail-safe behavior** when signals are stale/missing.

### Non-goals
- Replacing task-level retry/budget mechanics.
- Building a market/futarchy allocator (this is operational gating, not strategic optimization).
- Blocking task creation; this gate blocks **dispatch**, not intake.

---

## 3) Where the gate lives

## Decision
**Authoritative gate lives in Task Executor dispatch path**, with snapshot produced by a dedicated local evaluator.

### Components
1. **`scripts/dispatch_gate_evaluator.py` (new)**
   - Reads local signals.
   - Produces normalized decision snapshot JSON.
   - Writes: `data/task-dashboard/dispatch_gate.json`.

2. **`task-executor.mjs` (existing, modified)**
   - Replaces/extends `evaluateAllocationGate(...)` to read `dispatch_gate.json`.
   - Enforces decision at dispatch time.

3. **Dashboard API (`task_dashboard_server.py`, modified)**
   - New endpoint: `GET /api/dispatch-gate` returning snapshot + freshness metadata.

4. **Watchdog (`watchdog.sh`, modified)**
   - Reads `/api/dispatch-gate` and alerts on transitions to degraded/closed or stale gate.

Why this split:
- Executor remains source of truth for enforcement.
- Evaluator is reusable by watchdog/dashboard and can run independently.
- No extra network service required.

---

## 4) Signals feeding gate decision

Signals are grouped by severity class.

### A. Hard-stop signals (can close gate)
1. **Provider availability hard-fail**
   - No healthy providers/models available for runnable tasks.
   - Source: model health snapshot / provider status fields.

2. **Budget exhausted**
   - Daily/period spend >= configured cap.
   - Source: usage snapshots/report + policy config.

3. **Rate-limit circuit open (severe)**
   - Burst of 429/cooldown incidents over threshold and no healthy fallback provider.

4. **Manual operator close**
   - Explicit override file/env to force gate closed.

### B. Degrade signals (gate open but selective)
1. **Budget low-watermark** (e.g., <= 20% remaining)
2. **Provider degraded** (fallback-only, elevated error rate)
3. **Concurrency near saturation** (active >= configured threshold)
4. **High blocked/exhausted growth rate** (recent trend)

### C. Informational signals (do not block by themselves)
1. Queue length / oldest pending age
2. Human review backlog
3. SLO transient breaches unrelated to model capacity

---

## 5) Gate states + semantics

Use explicit enum:
- `OPEN` — normal dispatch.
- `DEGRADED` — selective dispatch only.
- `CLOSED` — deny new dispatches.
- `UNKNOWN` — evaluator unavailable/stale (policy-driven fail-open/fail-closed).

## Policy default
- **OPEN**: dispatch all eligible tasks.
- **DEGRADED**:
  - allow `critical`/`high` work + review tasks
  - defer `medium`/`low` work with `retryAfter`
- **CLOSED**:
  - deny all new dispatches
  - do not kill in-progress runs
  - continue observation + auto-reopen checks
- **UNKNOWN**:
  - if snapshot stale beyond TTL, treat as `CLOSED` for safety (recommended)
  - optional override for fail-open during controlled maintenance

---

## 6) Decision snapshot schema

`data/task-dashboard/dispatch_gate.json`

```json
{
  "state": "OPEN|DEGRADED|CLOSED|UNKNOWN",
  "decision": "allow|deny|degrade",
  "reasonCodes": ["budget_low", "provider_degraded"],
  "summary": "Budget low and provider fallback active",
  "generatedAt": "2026-03-04T06:40:00Z",
  "validUntil": "2026-03-04T06:42:00Z",
  "retryAfterSec": 120,
  "signals": {
    "budget": {"limitUsd": 50, "usedUsd": 42.5, "remainingUsd": 7.5, "remainingPct": 15},
    "capacity": {"activeRuns": 2, "maxConcurrent": 2, "perAgentSaturated": ["coder"]},
    "providers": {"healthy": ["openai-codex"], "unhealthy": ["cerebras"], "fallbackActive": true},
    "rateLimit": {"events15m": 6, "circuitOpen": true}
  },
  "policy": {
    "version": "v1",
    "degradedAllowsPriorities": ["critical", "high"],
    "staleTtlSec": 180
  }
}
```

---

## 7) Enforcement in dispatcher

At each dispatch attempt:
1. Load gate snapshot.
2. If stale/missing => `UNKNOWN` policy.
3. Apply state rules:
   - `CLOSED`: no dispatch.
   - `DEGRADED`: allow only policy-allowed tasks.
   - `OPEN`: allow.
4. Write per-task metadata:
   - `metadata.allocationGate.decision`
   - `metadata.allocationGate.reason`
   - `metadata.allocationGate.checkedAt`
   - `metadata.retryAfter` when denied/deferred

This keeps current executor metadata behavior compatible.

---

## 8) Watchdog monitoring model

Watchdog should stop scraping inferred gate hints from `/api/models` and instead use `/api/dispatch-gate`.

Checks:
1. Endpoint reachable.
2. Snapshot freshness (`now <= validUntil` + max stale tolerance).
3. State transition detection:
   - OPEN → DEGRADED/CLOSED: notify immediately.
   - DEGRADED/CLOSED → OPEN: recovery notification.
4. Persistent closed gate alert (e.g., >10 min).

Alert payload should include:
- state
- reasonCodes
- remaining budget
- provider healthy/unhealthy counts
- retryAfterSec

---

## 9) Dashboard visibility

Add “Dispatch Gate” card/strip with:
- current state badge (green/yellow/red/gray)
- top reason codes
- budget remaining %
- provider health summary
- freshness age
- “since” timestamp for current non-open state

API use:
- `GET /api/dispatch-gate`

Optional second panel:
- transition history from `data/task-dashboard/dispatch_gate_history.jsonl`

---

## 10) Policy config (new file)

`openclaw-config/dispatch-gate.policy.json`

Fields:
- `budget.dailyUsdLimit`
- `budget.degradedThresholdPct`
- `rateLimit.events15mDegraded`
- `rateLimit.events15mClosed`
- `freshness.ttlSec`
- `degraded.allowedPriorities`
- `unknown.failMode` (`closed` recommended)
- `manual.override` (`open|degraded|closed|none`)

---

## 11) Implementation plan (phased)

### Phase 1 — deterministic MVP
- Implement evaluator with available local signals only.
- Add `/api/dispatch-gate`.
- Update executor to enforce state.
- Update watchdog to monitor new endpoint.

### Phase 2 — budget integration hardening
- Integrate real usage rollups (daily/weekly).
- Add budget trend signal and burn-rate alarms.

### Phase 3 — UX + analytics
- Add gate transition history and dashboard timeline.
- Add root-cause drilldown links (incidents, model status, queue stats).

---

## 12) Failure modes and guardrails

1. **Evaluator missing/stuck**
   - snapshot stale -> `UNKNOWN` handling.
2. **Signal source unavailable**
   - mark signal `unknown`; do not silently assume healthy.
3. **Flapping between states**
   - add hysteresis/min-dwell (e.g., 2 clean windows to reopen).
4. **Over-blocking low-priority work**
   - degraded mode instead of immediate full close when possible.

---

## 13) Explicit handoff questions for Kelvin

1. Budget basis: strict daily USD cap vs rolling burn-rate cap?
2. In degraded mode, should `medium` priority ever pass (e.g., if no critical/high queue)?
3. `UNKNOWN` fail mode: always closed, or fail-open during daylight ops window?
4. Should review tasks bypass closed gate (for recovery), or only human review?

---

## 14) Acceptance criteria for T755

- A written policy with explicit state machine and signals.
- Clear ownership of enforcement point (dispatcher).
- Watchdog integration path defined (new endpoint + transitions).
- Dashboard visibility plan defined.
- Open design questions called out for Kelvin approval.
