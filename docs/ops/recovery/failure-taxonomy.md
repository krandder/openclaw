# T616 — Recovery Failure Taxonomy + Detector Inventory Baseline

Date: 2026-02-26 (UTC)  
Parent: T593 (Automatic recovery cronjobs)

## Evidence commands used (current-state only)

1. Detector sources in watchdog:
   - `rg -n "Checking gateway health|Checking executor service|Checking dashboard service|Checking pairing status|Checking for stuck tasks|Checking dashboard SLO \+ allocation health|human_overdue|fallback_active|allocation health decision|SLO breach|SLO recovered" scripts/watchdog.sh`
2. Detector sources in task executor:
   - `rg -n "reconcileOrphans|autoRecoverRateLimitedBlockedTasks|maybeHandleHumanReview|evaluateAllocationGate|MAX_CHILD_RUNTIME_MS|retry-exhausted|agent-timeout|rate-limit" scripts/task-executor.mjs`
3. 7-day incident baseline and MTTR estimate artifact:
   - `python3 ... -> docs/ops/recovery/t616-baseline-metrics.json` (see artifact in this folder)
4. Baseline metric extract:
   - `python3 - <<'PY' ... print(window, incidentCount, outageProxyCount, outagePerDay, restartCounts, staleExporterCronIncidents, mttrMedianSeconds, mttrPairCount)`
5. Runtime snapshots:
   - `cat data/task-dashboard/exporter-heartbeat.json`
   - `cat data/cron-health.json`
   - `tail -n 120 logs/watchdog.log`
   - `tail -n 120 logs/task-executor.log`

---

## 1) Failure taxonomy (recoverable vs non-recoverable)

### Recoverable classes (current automation already acts)

1. **Service process down (gateway/executor/dashboard)**
   - Detector: watchdog service checks (`scripts/watchdog.sh`, lines 86-160).
   - Recovery: one restart attempt + notify route.
   - Class: recoverable, bounded retry.

2. **Repair pairing drift / pending repair approvals**
   - Detector: `openclaw devices list --json` repair flag check (`scripts/watchdog.sh`, lines 163-237).
   - Recovery: auto-approve pending repair requests.
   - Class: recoverable with moderate false-positive risk.

3. **Task orphaning (in-progress with no live child >20m)**
   - Detector: `reconcileOrphans()` (`scripts/task-executor.mjs`, lines 581-618).
   - Recovery: revert status to `pending`/`review`, emit incident.
   - Class: recoverable.

4. **Rate-limit circuit recovery**
   - Detector: blocked tasks with `lastErrorType=rate_limit` and healthy windows (`scripts/task-executor.mjs`, lines 620-657).
   - Recovery: auto-unblock to queue.
   - Class: recoverable.

5. **Hung child runtime (>10m)**
   - Detector: active-run elapsed check (`scripts/task-executor.mjs`, lines 960-964).
   - Recovery: SIGKILL + ops alert.
   - Class: recoverable, but may still surface as failure if retries exhaust.

6. **SLO breach/recovery transitions**
   - Detector: `/api/slo` + state transitions (`scripts/watchdog.sh`, lines 474-545).
   - Recovery behavior: alert-state management + incident emission (not direct remediation).
   - Class: partially recoverable (signal-level recovery, not root-cause recovery).

### Non-recoverable / escalation classes (current automation cannot fully fix)

1. **Retry exhausted / repeated agent crash loops**
   - Detector: `retryCount > MAX_RETRIES` (`scripts/task-executor.mjs`, lines 868-891).
   - Outcome: task blocked, human intervention required.

2. **Allocation gate deny / provider unavailable**
   - Detector: `evaluateAllocationGate()` (`scripts/task-executor.mjs`, lines 432-465).
   - Outcome: dispatch deferred; requires provider/model health correction.

3. **Configuration drift in cron/systemd/script paths**
   - Evidence: incident `T515 found missing script paths in active cron/systemd config` (in `docs/ops/recovery/t616-baseline-metrics.json` under `staleExporterCronIncidents.examples[0]`).
   - Outcome: not auto-repaired by watchdog/task-executor.

4. **Unknown ownership / unclear on-call boundaries**
   - Evidence: detector inventory owner field is unresolved across detectors (`docs/ops/recovery/detector-inventory.csv`).
   - Outcome: escalation path exists but accountability is weak.

---

## 2) Existing detector coverage baseline

Canonical detector table is in:
- `docs/ops/recovery/detector-inventory.csv`

Coverage summary from inventory:
- Watchdog detectors: **10**
- Task-executor detectors: **6**
- Declared explicit owner records: **0** (all `unknown (no declared owner)`)

---

## 3) Measured 7-day baseline metrics (from artifact)

Source artifact:
- `docs/ops/recovery/t616-baseline-metrics.json`

Window:
- `2026-02-19T05:35:17Z` → `2026-02-26T05:35:17Z`

Measured values:

- **Incident volume (all categories):** `282`
- **Outage-frequency proxy count:** `72`
  - Proxy definition used: categories in `{health-check-fail, deploy-failure, agent-timeout, agent-crash, retry-exhausted}`
  - Per-day split:
    - `2026-02-24`: `1`
    - `2026-02-25`: `34`
    - `2026-02-26`: `37`

- **MTTR estimate (recoverable rate-limit pairs):**
  - Method: time delta between a rate-limit failure incident and next `Auto-recovered rate-limited task` incident for same `task_id`
  - Pair count: `14`
  - Median: `34,835.147s` (~`9.68h`)
  - Mean: `32,516.280s` (~`9.03h`)

- **Restart counts (watchdog log-derived):**
  - Gateway restart success: `0`
  - Gateway restart failed: `0`
  - Executor restart success: `0`
  - Executor restart failed: `0`
  - Dashboard restart success: `0`
  - Dashboard restart failed: `0`

- **Stale exporter/cron incidents:** `1`
  - Example captured in artifact: `2026-02-25T17:09:44.596+00:00`, source `task-audit`, category `config-error`, summary `T515 found missing script paths in active cron/systemd config`

Notes on measurement limits:
- No explicit resolved timestamps for most incident classes, so MTTR is an **estimate** from pairable recovery events (rate-limit class only).
- Last-7-day window is bounded by available local incident files in `data/incidents/`.

---

## 4) Gap list (ranked by impact + confidence)

1. **No explicit detector ownership metadata**
   - Impact: **High**
   - Confidence: **High**
   - Evidence: all rows in `detector-inventory.csv` have `unknown (no declared owner)`.
   - Mitigation: add owner-of-record per detector (primary + backup) in inventory and service docs.

2. **Exporter staleness has heartbeat data but no explicit watchdog stale-age enforcement**
   - Impact: **High**
   - Confidence: **Medium**
   - Evidence: `data/task-dashboard/exporter-heartbeat.json` exists; watchdog detector list (lines 86-570) does not include exporter-heartbeat age check.
   - Mitigation: add stale threshold detector + alert/remediation hook.

3. **Cron health file exists but no direct watchdog detector for cron miss/stale worker**
   - Impact: **High**
   - Confidence: **Medium**
   - Evidence: `data/cron-health.json` contains summary/jobs; current watchdog checks do not parse this file.
   - Mitigation: add cron-miss detector (job lateness + consecutive errors) to watchdog.

4. **MTTR instrumentation incomplete for non-rate-limit classes**
   - Impact: **Medium-High**
   - Confidence: **High**
   - Evidence: many incidents have `resolved=false` and no paired recovery marker; only rate-limit class gives measurable pairing.
   - Mitigation: add incident lifecycle links (`start_id`, `resolved_by`, `resolved_at`) for each detector class.

5. **SLO checks frequently report failures with `alloc=unknown` in watchdog loop**
   - Impact: **Medium**
   - Confidence: **High**
   - Evidence: repeated log lines in `logs/watchdog.log` tail show `alloc=unknown slo_fail=4`.
   - Mitigation: normalize dashboard allocation API contract and classify unknown state explicitly (healthy-degraded-failed).

6. **Restart paths are unexercised in this 7-day window (all zero counts)**
   - Impact: **Medium**
   - Confidence: **High**
   - Evidence: `restartCountsFromWatchdogLog` all zeros in baseline artifact.
   - Mitigation: run controlled restart-path drills and record expected detector/alert behavior.

---

## 5) Sufficiency assessment for implementation decisions

This baseline is sufficient to start T593 implementation work **without re-discovery** because it now provides:
- concrete detector inventory and signal mapping,
- empirical 7-day incident/outage and MTTR baseline,
- explicit gap backlog prioritized by impact/confidence,
- direct command/artifact evidence for each major claim.

Open risks to close during implementation:
- ownership assignment,
- exporter/cron stale detectors,
- richer MTTR lifecycle instrumentation.
