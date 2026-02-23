# Reliability Run Report

## 2026-02-20T05:25:59Z
- Findings:
  - Gateway was running and listening on 127.0.0.1:18789 (PID 1768059).
  - Task worker lastStatus=ok, but prior run history included "Unknown model: anthropic/claude-3-7-sonnet" errors.
  - Active lane leases present: 2 active (T454, T425). Host safety probe returned NO_REPLY in this run.
- Actions taken:
  - Removed all Anthropic model references from /home/ubuntu/.openclaw/openclaw.json (claude aliases + anthropic model keys).
  - Restarted gateway via SIGUSR1 to apply config.
- Verification:
  - Config now contains no anthropic/claude references.
  - Gateway restarted successfully (PID 1768059; new log entries at 05:25:35Z).
- Remaining risks:
  - Telegram getUpdates 409 conflicts persist in logs.
  - Voyage embeddings 429s continue until billing/limits resolved.
  - Task worker runs still report missing commands (taskmaster/apply_patch) in recent history.
- Next experiment:
  - Run the next task worker cycle and confirm no unknown-model errors post-config change.
## Run 2026-02-20T13:08:07Z
- Findings: host health probe CRITICAL because whatsapp-personal-listener.service inactive; worker cron returning NO_TASK.
- Actions: restarted whatsapp-personal-listener.service.
- Verification: service is-active=active; status shows running node listener and inbound log path.
- Remaining risks: WhatsApp disconnects (code=428), unit warning (StartLimitIntervalSec in Service), Telegram 409 conflicts, Voyage 429s.
- Next experiment: fix unit StartLimitIntervalSec placement + monitor 30m for disconnects.

## Run 2026-02-20T13:11Z

Findings:
- host_safety_probe returned NO_REPLY (clear). safe_mode.json shows CLEAR (load_ratio=1.17, disk_root_used=69.0%).
- Gateway listening on 127.0.0.1:18789 (pid 1768059).
- Worker cadence healthy (lastRunAtMs 1771592440784, consecutiveErrors=0) but active lane leases are 0.

Actions:
- Ran worker_kick (reported KICKED count=2, lanes_active=0).
- Added scripts/lane_occupancy_probe.py and verified WARN lane_occupancy active=0.
- Updated reliability-improvement-checklist R-05 to in-progress (next: wire probe to cron/alerts).

Verification:
- lane_occupancy_probe.py output WARN active=0 min=2 lanes=none.
- leases.json still shows activeCount=0 after kick.

Remaining risks:
- Lane occupancy at 0 means throughput remains stalled if tasks are runnable.

Next experiment:
- Inspect worker cron run history + task_picker output for lease creation failures, then wire lane occupancy probe into cron alerting.
## Run 2026-02-20T14:10:32Z
- Findings:
  - Gateway is healthy and listening on loopback:18789.
  - Task worker cron continues to run successfully but emits TASK_ENVELOPE reasonCode=no_runnable_tasks.
  - Lane occupancy is 0; probe now classifies root cause as `no_runnable_tasks` instead of generic zero-lane warning.
- Actions:
  - Patched `/home/ubuntu/.openclaw/workspace/scripts/lane_occupancy_probe.py` to read current lease schema (`/home/ubuntu/.openclaw/workspace/data/lane-runtime/leases.json` with `items[]`) and attach reason context.
  - Added `/home/ubuntu/.openclaw/workspace/scripts/lane_occupancy_alert.py` to suppress empty-queue noise and emit alerts only when low occupancy is actionable.
  - Added cron job `c4f5b762-b55b-4371-a95d-e7bf9da8e902` (`Lane occupancy guard (runnable-task aware)`) on 5-minute cadence with dedup and silent Telegram delivery.
- Verification:
  - `python3 /home/ubuntu/.openclaw/workspace/scripts/lane_occupancy_probe.py --min-lanes 2 --json` => `{"activeCount":0,"reason":"no_runnable_tasks"}`.
  - `python3 /home/ubuntu/.openclaw/workspace/scripts/lane_occupancy_alert.py --min-lanes 2` => `NO_REPLY` (expected suppression).
  - `openclaw cron run c4f5b762-b55b-4371-a95d-e7bf9da8e902 --expect-final` => `{"ok":true,"ran":true}`, job state `lastStatus=ok`.
- Remaining risks:
  - Worker throughput remains stalled because task inventory has pending tasks but all are effectively non-runnable (`blocker=requires_retriage`).
- Next experiment:
  - Clear stale retriage blockers on at least two stabilization tasks and verify picker returns a task id (not NO_TASK), then confirm lanes rise to >=2.

## Run 2026-02-20T15:04:48Z
- Findings: host_safety_probe NO_REPLY; safe_mode CLEAR; gateway listening on 127.0.0.1:18789; lane_occupancy activeCount=0 (reason=runnable_tasks_available).
- Actions: cleared requires_retriage blockers on T147 and T333; logged TASK_LOG; ran taskmaster_sync and worker_kick.
- Verification: task_picker_idempotent selects T147 (blocker=null); lane_occupancy_probe reason=runnable_tasks_available.
- Remaining risks: lane occupancy still 0; leases not created immediately.
- Next experiment: watch worker cron for 30m; if still 0, inspect cron run logs + lease creation path.

## Run 2026-02-20T15:31:33Z
- Findings:
  - Dashboard latest-runs panel looked stale because global run feed deduped by `runId`.
  - Worker run history currently reuses the same cron `runId` (`cronrun:9ee5f43b-8b25-4c7d-9f02-758caf30465e`) across many envelope events, so dedupe collapsed new runs.
  - Health snapshot: gateway listening on 127.0.0.1:18789, dashboard service active on 100.71.71.17:3000, safe_mode_guard and host_safety_probe both `NO_REPLY` (clear), lane_occupancy still `activeCount=0` with reason `runnable_tasks_available`.
- Actions:
  - Patched `/home/ubuntu/.openclaw/workspace/scripts/task_dashboard_server.py` in `_latest_runs` (global mode) to stop deduping rows by `runId`.
  - Restarted `task-dashboard.service`.
  - Added checklist item R-08 and marked it done.
- Verification:
  - `python3 -m py_compile /home/ubuntu/.openclaw/workspace/scripts/task_dashboard_server.py` passed.
  - `curl http://100.71.71.17:3000/api/runs/latest?limit=5` now returns multiple consecutive rows with the same `runId` but different `endedAtIso` values (e.g., 15:21:42, 15:12:00, 15:05:24, 15:04:53, 15:01:33).
- Remaining risks:
  - Task-scoped latest-runs still groups by `runId`, so long-lived reused run IDs can appear as a single extended run on `/tasks/<id>`.
  - Throughput issue remains (lane occupancy 0 despite runnable tasks).
- Next experiment:
  - Adjust task-scoped `/api/runs/latest?taskId=<id>` grouping so each worker_envelope event is visible even under reused run IDs.

## Run 2026-02-20T15:53:18Z
- Findings:
  - Latest-runs gap reproduced: worker_envelope rows exist at 15:31:49 then 15:38:22+ (UTC), despite 30s kicker cadence.
  - `openclaw-worker-kick.timer` is healthy and fires every ~30s; journal shows repeated `KICKED count=2 lanes_active=0 target=2 missing=2`.
  - Critical observability gap: worker_kick fire-and-forgets `openclaw cron run` and does not capture response (`ran=true/false reason=already-running/not-due/error`), so KICKED logs can be false positives.
  - During the apparent gap, `run_task_map` contains frequent `selected` events for T404 every ~45s; these come from dashboard export path (`task_state_export.py` -> `task_picker.py --json` shadow reconciliation), not from completed worker envelopes.
  - `cron.run` semantics confirmed from source: if `job.state.runningAtMs` is set, result is `{"ok":true,"ran":false,"reason":"already-running"}`.
- Actions:
  - Per user request, no runtime behavior fix applied yet.
  - Updated checklist to refine R-07 next action and added R-09 for kick acceptance telemetry.
- Verification evidence:
  - `systemctl --user status openclaw-worker-kick.timer` => active/waiting with 30s trigger cadence.
  - `journalctl --user -u openclaw-worker-kick.service --since 15:00` => continuous 30s KICKED entries.
  - `/home/ubuntu/.openclaw/cron/runs/a79546d4-b303-4bf5-938b-b972a6b2ebeb.jsonl` => no finished rows between 15:31:37 and 15:39:25.
  - `/home/ubuntu/.openclaw/workspace/data/lane-runtime/run_task_map.jsonl` => repeated `selected` entries between those times.
- Remaining risks:
  - Without kick outcome telemetry, lane starvation windows cannot be reliably root-caused (acceptance vs already-running vs timeout).
  - Reused runId (`cronrun:<sessionId>`) remains ambiguous for per-execution tracking.
- Next experiment:
  - Implement R-09 instrumentation only (no policy change): persist kick attempt/outcome timeline and overlay it in dashboard beside latest-runs.
## 2026-02-20T16:07:06Z
- Findings: host_safety_probe NO_REPLY; safe_mode_guard NO_REPLY; gateway listening on 127.0.0.1:18789 (PID 1768059). Worker cron running; lane occupancy activeCount=1 (minLanes=2) with runnable_tasks_available.
- Actions: Added worker-kick outcome telemetry to /home/ubuntu/.openclaw/workspace/data/worker_kick/outcomes.jsonl and updated scripts/worker_kick.py to record kick outcomes and classify timeout.
- Verification: outcomes.jsonl now contains kick entries (latest outcome=timeout with durationMs ~25030).
- Remaining risks: cron.run timeouts during worker_kick; lane occupancy below target.
- Next experiment: surface kick outcomes in dashboard and correlate with runningAtMs to determine why cron.run is timing out.
## 2026-02-20T16:18:21Z
- Investigation: blocked-task spike analysis requested.
- Evidence: last 2h TASK_LOG blocked events=17; blocker mix requires_retriage=11, paused_by_user_request=2, stabilization_focus_active=2, worker_contract_runtime_error=1.
- Root cause: pending tasks with blocker=requires_retriage are still selected by picker policy (pending deemed runnable by deps only), then normalized back to blocked by worker/guard paths, causing repeated blocked markings.
- Secondary contributor: task_id_mismatch runtime errors observed around 16:06-16:14 UTC (T190/T197/T287/T440/T442/T445 sequence), increasing normalization churn and one runtime escalation (T147).
- Action taken: moved checklist with R-10 done and R-11 pending prevention task.
- Next experiment: add blocker-aware pending gate in picker and verify no normalize->blocked loops for 60m.

## Run 2026-02-20T16:22:31Z
- Findings:
  - R-09 telemetry capture was partially in place, but dashboard lacked visibility and outcome taxonomy was inconsistent.
  - Latest-runs still lacked a true per-execution identifier even though runId is reused across many worker executions.
  - Admission behavior still depended heavily on worker job lock semantics (`runningAtMs`) instead of lane activity semantics.
- Actions:
  - Reworked `/home/ubuntu/.openclaw/workspace/scripts/worker_kick.py` to emit hard kick telemetry for every kick cycle with normalized outcomes `{ran|already-running|not-due|timeout|error}`, timestamp fields, and full lane occupancy snapshot (`laneSnapshot`).
  - Added lane-semantic stale-lock recovery in `worker_kick.py`: if there is no active/fresh lane heartbeat and prior run is ended/stale, clear stale running lock before retry admission.
  - Added sequential execution identity in `/home/ubuntu/.openclaw/workspace/scripts/task_worker_envelope_guard.py`: monotonic `execSeq` persisted in state and `execId=<jobId>:<runAtMs>:<seq>` emitted on each worker_envelope event.
  - Updated dashboard backend/frontend (`task_dashboard_server.py`, `task_dashboard_app.js`) to:
    - show `execId` as primary identity in Latest runs,
    - expose `/api/worker-kicks/latest` (global + task filter),
    - render latest kick attempts panel in Overview,
    - render task-filtered kick attempts panel on `/tasks/<id>` session page.
- Verification:
  - Syntax checks passed:
    - `python3 -m py_compile` on updated Python scripts.
    - `node --check /home/ubuntu/.openclaw/workspace/scripts/task_dashboard_app.js`.
  - API evidence:
    - `/api/runs/latest?limit=3` now returns rows with `execId` and monotonic `execSeq`.
    - `/api/worker-kicks/latest?limit=6` returns normalized kick outcomes including `not-due` rows and embedded lane snapshot context.
    - `/api/worker-kicks/latest?taskId=147&limit=5` returns task-filtered kick telemetry.
  - Data evidence:
    - `/home/ubuntu/.openclaw/workspace/data/lane-runtime/run_task_map.jsonl` now records `execSeq` and `execId` on new `worker_envelope` events.
    - `/home/ubuntu/.openclaw/workspace/data/worker_kick/outcomes.jsonl` now includes lane snapshot + standardized outcome values on each cycle.
- Remaining risks:
  - Some historical kick rows still show pre-fix parse artifacts (`reason="}"`) from earlier telemetry format.
  - Worker/gateway timeout errors can still occur under load; telemetry now explains them but does not fully eliminate root causes.
- Next experiment:
  - Compare 30-minute windows of `Latest runs` vs `Latest kick attempts` to confirm unexplained gaps shrink, then decide whether to move to two worker-slot jobs (R-10) for stronger lane isolation.
## 2026-02-20T16:47:21Z
- User policy alignment: do not give up on tasks without concrete blockers.
- Implemented fixes:
  - Patched `scripts/task_worker_envelope_guard.py` so `task_id_mismatch` runtime errors do not escalate to `worker_contract_runtime_error` blocked state.
  - Patched `scripts/task_picker.py` auto-claim path to clear stale `blocker`/`blockerDetails` when claiming pending tasks.
  - One-time queue cleanup: converted retriage-only blocked tasks to pending (`T190,T197,T287,T404,T440,T442,T445`) and reopened `T147` (blocked only by mismatch runtime escalation).
- Verification:
  - `python3 -m py_compile` passed for both patched scripts.
  - `task_picker_idempotent --json` selects runnable pending tasks (example output selected T197 pending, blocker null).
  - Post-change status snapshot: blocked_total=11; `requires_retriage` appears only on pending/stuck, not blocked.
  - Last-15m counters at capture: blocked events=0, runtime_error_escalated=0.
- Remaining risks:
  - envelope/selection identity mismatch source still present; retries continue to consume run budget.
  - Some tasks now block on concrete dependencies (e.g., `aws_cli_or_operator_access_required`, `dashboard_bind_target_mismatch`).
- Next experiment:
  - instrument and fix producer of mismatched envelope task IDs so retries convert into successful continuations/done outcomes.
## 2026-02-20T17:08:44Z
- Findings:
  - Telegram progress ping transport was still active via systemd script path even though cron job `Tasks progress ping` was disabled.
  - Reproducible Telegram/chat `404 status code (no body)` traced to session-level model routing: `agent:orchestrator:telegram:direct:1129753305` and `agent:orchestrator:main` were executing with `provider=cerebras model=difficulty-medium`.
  - Root cause of 404: stale session model contract pinned to Cerebras `difficulty-medium` alias; this path returns 404 from provider endpoint. For direct Telegram session, plain `modelProvider/model` state was not sufficient to force routing and required explicit session model patch.
- Actions:
  - Removed Telegram delivery in `/home/ubuntu/.openclaw/workspace/scripts/progress_ping_run.sh` (local-only write to `/tmp/openclaw-progress-ping.last`).
  - Patched session routing for `agent:orchestrator:main` and `agent:orchestrator:telegram:direct:1129753305` to OpenAI Codex model via `sessions.patch` and restarted `openclaw-gateway.service`.
- Verification evidence:
  - `rg` on progress ping script: no `openclaw message send`; script now logs local-only output.
  - Smoke 1: `/usr/local/bin/openclaw agent --agent orchestrator --message "Reply with exactly OK" ...` => `OK`.
  - Smoke 2: `openclaw gateway call agent ... sessionKey=agent:orchestrator:telegram:direct:1129753305` => payload `OK`, provider `openai-codex`, model `gpt-5.3-codex`.
  - `sessions.list` now shows both keys on `openai-codex/gpt-5.3-codex`.
- Remaining risks:
  - Other dormant sessions may still carry stale `cerebras/difficulty-*` history and can regress when reactivated.
- Next experiment:
  - Add a deterministic stale-session model migration scanner + remediation script and surface counts in dashboard health.
Run 2026-02-20T17:33:03Z:
- Findings: lane occupancy dipped below target (activeCount=1) while host_safety was CLEAR; gateway listening on 127.0.0.1:18789.
- Actions: enhanced lane_occupancy_probe to include lastWorkerFinishAtMs/lastWorkerFinishAgeSec; ran worker_kick to top up lanes.
- Verification: lane_occupancy_probe --json shows new fields and activeCount=2 after kick; worker_kick output KICKED count=1.
- Remaining risks: lane occupancy may dip again if worker run stalls; monitor lastWorkerFinishAgeSec.
- Next experiment: watch 30m lane occupancy trend using new fields; correlate with cron run history.
## 2026-02-20T17:45:42Z
- Investigation target: T147 (`/tasks/147`) showed repeated parent-wait cycles and mismatch noise.
- Findings:
  - T147 was pending as a split parent waiting on unfinished child T333, not permanently blocked.
  - T147 still carried stale `stuckReason=timebox_exceeded_40m` metadata while non-stuck.
  - `task_id_mismatch` spikes on other tasks (e.g., T405/T479) were contract extraction artifacts from long-lived session logs mixing envelope lines with unrelated picker tool results.
- Fixes applied:
  - `scripts/task_parent_autoclose.py`: clear stale stuck metadata when yielding parent to pending.
  - `scripts/task_picker.py`: clear stale stuck metadata during pending->in-progress auto-claim.
  - `scripts/task_worker_envelope_guard.py`: extract contract from assistant envelope lines only; stop using toolResult picker payloads as selected-task authority.
  - One-time normalization: cleared T147 stale stuck metadata and wrote TASK_LOG evidence line.
- Verification evidence:
  - py_compile clean for all touched scripts.
  - T147 state now shows `stuckReason=null` and `stuckAtMs=null`.
  - Direct function check: `_extract_session_contract(9ee5f43b-8b25-4c7d-9f02-758caf30465e)` -> `selectedTaskId=147`, envelope `taskId=147`.
- Remaining risks:
  - Need observation window to confirm no fresh mismatch churn.
  - T333 still pending; parent T147 completion remains gated by child completion + acceptance threshold.
- Next experiment:
  - Observe mismatch counters for 60 minutes and close/advance T333 so T147 can converge to done.

Run 2026-02-20T18:02:42Z:
- Findings: gateway listening on 127.0.0.1:18789 (PID 2069784); lane_occupancy_probe activeCount=2 (T147, T405) with reason=healthy; worker cadence healthy (lastRunAtMs=1771610361610, consecutiveErrors=0); host_safety_probe NO_REPLY (clear).
- Actions: Fixed WhatsApp personal listener unit to move StartLimitIntervalSec/StartLimitBurst into [Unit] and set Restart=always; reloaded user systemd and restarted whatsapp-personal-listener.service.
- Verification: systemctl --user is-active whatsapp-personal-listener.service => active; unit shows StartLimitIntervalSec/StartLimitBurst under [Unit] and Restart=always.
- Risks: Telegram 409 conflicts and Voyage 429s remain on backlog; requires_retriage churn should continue to be monitored.
- Next: Monitor WhatsApp listener stability for 30 minutes, then mark R-06 done if no disconnects or StartLimit warnings.

Run 2026-02-20T18:40:12Z
- Findings
  - Worker context-overflow loop identified on cron Task worker session key (`agent:orchestrator:cron:a79546d4-b303-4bf5-938b-b972a6b2ebeb`), with repeated `context_length_exceeded` and no durable progression.
- Actions taken
  - Implemented overflow-aware session recovery in `/home/ubuntu/.openclaw/workspace/scripts/task_worker_envelope_guard.py`.
  - Guard now detects overflow summaries, resets overflowing session artifacts, and emits `worker_session_reset` evidence.
  - Executed one-time deep worker session cleanup (gateway stop, stale worker session key cleanup, stuck session file deletion, gateway restart).
- Verification
  - Guard JSON run: `processed=1`, `outcomes=[pivot]`, `forceKick=true`.
  - Runtime evidence line present: `state=worker_session_reset`, `reason=context_overflow_session_reset`.
  - Post-fix worker runs use fresh sessionId `a2d81a28-3575-4196-b34e-dec4731f1342` and recent summaries are non-overflow.
- Remaining risks
  - Some CLI callers still log `device_token_mismatch` unauthorized warnings.
- Next experiment
  - Track 60-minute overflow-free window; if violated, add restart cooldown hook in guard to clear persistent stale session state automatically.
## Run 2026-02-20T19:02:31Z
- Findings: gateway active/listening; lane_occupancy_probe activeCount=10 (healthy); host_safety_probe NO_REPLY (clear). Telegram getUpdates 409 conflicts observed earlier while fallback bots were running.
- Actions: disabled/stopped claude-telegram-bot.service and codex-telegram-bot.service to remove duplicate Telegram pollers.
- Verification: services inactive, processes gone, last 5 minutes of gateway logs show no 409 conflicts.
- Risks: need 30-minute no-409 window before declaring resolved.
- Next: watch gateway logs for 30 minutes; mark R-03 done if clean.
## Run 2026-02-20T19:07:30Z
- Findings: lane_occupancy_probe showed activeCount=10 despite target 2; leases owned by auto-picker and run_task_map shows task_picker auto-claim/heartbeat events.
- Actions: enforced auto-claim lane cap in task_picker.py; released extra active leases (kept T323 + T397) and reconciled task statuses via lane_phase4_audit --apply.
- Verification: lane_occupancy_probe now activeCount=2 with T323 + T397; py_compile ok.
- Risks: if LANE_AUTO_CLAIM remains enabled, monitor for re-expansion.
- Next: monitor 30 minutes for stable <=2 lanes.
## Run 2026-02-20T19:14:10Z
- Findings: terminal-status lease drift caused lane/task mismatch (e.g., T323 done with active lease).
- Actions: released leases on done/blocked in worker/autoclose paths; extended lane_phase4_audit to reclaim terminal-status active claims.
- Verification: lane_phase4_audit --apply reclaimed T323 lease; in-progress now 2 tasks (T397,T405); lane occupancy now 2/2.
- Risks: brief dashboard staleness window possible.
- Next: monitor 30-minute window for recurrence.
## Run 2026-02-20T19:24:00Z
- Findings: high blocker volume is concentrated in deterministic dependency failures and timebox churn, not generic worker instability.
- Evidence: T433 telegram 409 conflict, T287 non-isolated commit scope, T442 port 3002 service down; each appears as block + worker_envelope_blocked pair in TASK_LOG.
- Action: opened R-19 to add preflight gating before auto-claim.
- Next: implement blocker classifier/selection skip and track blocked-event reduction.
## 2026-02-20T19:24:51Z
- Findings:
  - Worker session reuse was caused by single-slot design (one Task worker cron id hardcoded in worker_kick/envelope_guard/probes).
  - After adding slot-2, both worker jobs are active with distinct session ids, but measured overlap windows are still zero in the last 20 minutes (likely cron serialization path).
- Actions:
  - Added second worker slot job `Task worker lane-2` (id `312adc5b-2a55-4965-abdf-23216aa139a1`) in `/home/ubuntu/.openclaw/cron/jobs.json`.
  - Patched multi-worker support in:
    - `/home/ubuntu/.openclaw/workspace/scripts/worker_kick.py`
    - `/home/ubuntu/.openclaw/workspace/scripts/task_worker_envelope_guard.py`
    - `/home/ubuntu/.openclaw/workspace/scripts/lane_occupancy_probe.py`
    - `/home/ubuntu/.openclaw/workspace/scripts/worker_cadence_diagnostics.py`
    - `/home/ubuntu/.openclaw/workspace/scripts/task_dashboard_server.py`
  - Set `/home/ubuntu/.openclaw/workspace/openclaw-config/openclaw.json5` `cron.maxConcurrentRuns=2` and restarted gateway/dashboard services.
  - Tuned kick dispatch timeout default to 8s so dual-slot kicks are emitted quickly.
- Verification:
  - `worker_cadence_diagnostics.py` reports `workerJobCount=2` and both ids present.
  - Secondary run log exists: `/home/ubuntu/.openclaw/cron/runs/312adc5b-2a55-4965-abdf-23216aa139a1.jsonl`.
  - Distinct worker sessions observed:
    - primary: `a2d81a28-3575-4196-b34e-dec4731f1342`
    - slot-2: `4a1be342-e685-48db-8170-9a09759b610a`
  - `run_task_map.jsonl` worker_envelope rows include `workerJobId` for both slots with slot-specific `execId` prefixes.
  - `worker_kick.py` now returns `KICKED count=2 ...` when lanes are missing and logs per-attempt `jobId` for both slots.
  - `lane_occupancy_probe --json` shows healthy active lanes (`activeCount>=2`).
- Remaining risks:
  - Measured overlap still `overlaps_last20m=0`; dual-slot sessions are working, but strict same-time execution may still be constrained by cron execution locking behavior.
- Next experiment:
  - Monitor overlap for another window under `cron.maxConcurrentRuns=2`; if zero persists, implement slot-2 launcher outside cron.run lock path while preserving envelope guard/status normalization.

## 2026-02-20T19:58:52Z
- Scope: execute approved anti-liberal-blocker bundle while preserving pending-task pickability.
- Applied changes:
  - Prompt hardening: updated both Task worker cron messages to contract v3 (escalation ladder before blocked, blocker taxonomy, blockerType/retryAfterSec schema guidance).
  - Stuck policy hardening: task_timebox_guard now marks stuck based on no meaningful progress instead of simple in-progress age; persists lastProgressAtMs.
  - Notification hardening: task_transition_notifier now suppresses duplicate BLOCKED/STUCK alerts per task+reason within dedupe window.
  - Checklist maintenance: R-19 refined to ordering/no-skip semantics; R-22/R-23/R-24 added and marked done.
- Evidence:
  - py_compile: OK for task_picker.py, task_worker_envelope_guard.py, task_timebox_guard.py, task_transition_notifier.py.
  - jobs.json verification: both worker IDs show contract v3 + ladder + blockerType markers.
  - Health snapshot: lane_occupancy activeCount=2; worker cadence stale=false; host safety clear.
- Residual risks:
  - external config-reload churn may cause transient gateway restart windows.
  - blocked-rate improvement and dedupe impact still require 60-minute production observation.
- Next step: run 60-minute metrics check for known precondition blockers and notifier suppression counts.
## Run 2026-02-20T20:01:55Z
- Findings: host_safety_probe CLEAR (load_ratio=1.14, disk_root_used=69%); safe_mode_guard NO_REPLY; gateway listening on 127.0.0.1:18789 (PID 2138661); lane_occupancy_probe activeCount=2 reason=healthy (T454,T400); worker_cadence_diagnostics stale=false with 2 worker jobs; no Telegram getUpdates 409 in last 40m; WhatsApp personal listener active with no disconnects/StartLimit warnings; worker slot overlap check last 60m shows overlapCount=0 (29 runs slot-1, 20 runs slot-2).
- Actions: marked R-03 (Telegram 409) and R-06 (WhatsApp listener stability) done; updated R-21 next action with overlap evidence.
- Verification: journalctl gateway shows no 409/getUpdates in last 40m; journalctl --user whatsapp-personal-listener shows no disconnect/StartLimit; systemctl --user is-active whatsapp-personal-listener.service => active; lane_occupancy_probe --json activeCount=2; worker overlap script reports overlapCount=0.
- Remaining risks: dual worker slots still serialized (no overlaps), so true parallelism unproven.
- Next experiment: monitor for overlap after another window; if still 0, move slot-2 launcher off cron service lock path.
## Run 2026-02-20T20:26:40Z
- Findings: worker envelope guard could misbind taskId across runs because session contract extraction used latest assistant envelope from whole session when summary lacked TASK_ENVELOPE.
- Actions: in /home/ubuntu/.openclaw/workspace/scripts/task_worker_envelope_guard.py added run-summary-first contract extraction and run-time-bounded session fallback constrained by selected-task hint.
- Verification: replayed problematic runs -> runAtMs 1771612960176 => taskId 455, 1771612976227 => taskId 479, 1771616416375 => taskId 400; py_compile OK; guard --json OK.
- Remaining risks: prior incorrect historical entries in run_task_map are not rewritten.
- Next experiment: monitor 60 minutes for zero new summary/envelope task misbindings.

[2026-02-20T21:01:30Z] Added worker_kick_latest.py helper for kick telemetry visibility; verified JSON output and health signals (gateway up, lane_occupancy=2, worker cadence healthy).

[2026-02-20T21:12:50Z] R-04 validated and unblocked: Voyage embedding probe OK, forced memory index + search smoke succeeded, and gateway logs showed no voyage/embedding 429 events in the prior 60m + validation window.

## Run 2026-02-20T22:03:56Z
- Findings: gateway listening on 127.0.0.1:18789; lane_occupancy activeCount=2; worker cadence healthy; worker_kick_latest contained scheduler errors reason=worker_job_missing (likely jobs.json mid-write).
- Actions: patched /home/ubuntu/.openclaw/workspace/scripts/worker_kick.py to add _read_json_with_retry and use it in _worker_jobs, reducing transient empty jobs reads. Added R-27 to checklist (in-progress).
- Verification: python3 -m py_compile scripts/worker_kick.py OK; worker_kick returned KICKED count=2; worker_kick_latest now shows no worker_job_missing entries (timeouts only).
- Remaining risks: worker_kick cron.run timeouts still present; continue monitoring kick outcomes.
- Next experiment: observe 30-minute window for zero worker_job_missing outcomes, then mark R-27 done.
## Run 2026-02-21T02:14:00Z
- Scope: apply requested model routing fixes + unpause tasks.
- Actions:
  - Updated lane worker cron payload models:
    - `/home/ubuntu/.openclaw/cron/jobs.json` job `a79546d4-b303-4bf5-938b-b972a6b2ebeb` -> `openai-codex/gpt-5.3-codex-spark`
    - `/home/ubuntu/.openclaw/cron/jobs.json` job `312adc5b-2a55-4965-abdf-23216aa139a1` -> `openai-codex/gpt-5.3-codex-spark`
  - Set `/home/ubuntu/.openclaw/workspace/data/control/pause_new_tasks.json` `pauseNewTasks: false`.
- Verification:
  - `openclaw cron run a79546d4-b303-4bf5-938b-b972a6b2ebeb` and `openclaw cron run 312adc5b-2a55-4965-abdf-23216aa139a1` both returned `{\"ok\": true, \"ran\": true}`.
  - Latest `/home/ubuntu/.openclaw/cron/runs/<job>.jsonl` entries now include fallback chain `openai-codex/gpt-5.3-codex-spark` then `openai-codex/gpt-5.3-codex`.
  - `pause_new_tasks.json` now records `pauseNewTasks: false`.
- Remaining risks:
  - Throughput is still gated by runnable-task availability (`lane_occupancy_probe --json` => activeCount=0, reason=runnable_tasks_available).
  - Active auth cooldown still impacts run success when both codex variants are unavailable.
## Run 2026-02-21T02:56:05Z
- Findings: `agent:orchestrator:main` and `agent:orchestrator:telegram:direct:1129753305` have no `providerOverride`/`modelOverride`; worker lane cron payloads for `a79546d4-b303-4bf5-938b-b972a6b2ebeb` and `312adc5b-2a55-4965-abdf-23216aa139a1` are `openai-codex/gpt-5.3-codex-spark`; pause flag remains false; gateway logs show no 404 errors; current failures are `openai-codex` cooldown failures.
- Actions: validated routing and pause state directly on ssh claw and re-read model/session state after prior edits.
- Verification:
  - `/home/ubuntu/.openclaw/openclaw.json` agent entries use `openai-codex/gpt-5.3-codex-spark` with fallback `openai-codex/gpt-5.3-codex`.
  - `openclaw models status --json` reports unusable profile `openai-codex:default` with cooldown `remainingMs=398987` until `2026-02-21T03:02:56.360000Z`.
  - `grep -i "404 status code (no body)" /tmp/openclaw-gateway.log` returned no matches.
- Remaining risks: both configured codex variants depend on one `openai-codex` auth profile, so a single profile cooldown still causes both to fail.
- Next experiment: add and test an alternative auth profile or alternate provider fallback to avoid complete outage during cooldown windows.
## Run 2026-02-21T03:00:05Z
- Findings: user-visible `All models failed ... cooldown` persists; issue is still at provider-level, not routing override.
- Verification:
  - `openclaw models status --json` reports one unusable profile `openai-codex:default` with `cooldownUntil=2026-02-21T03:02:56.360000Z` and `remainingMs=146638`.
  - `openclaw agent --agent orchestrator --message "just a ping" --json` fails with the same dual-model cooldown error.
- Interpretation: model-free CLI reads/settings still work (e.g., config/status), but `/usr/local/bin/openclaw agent` needs a usable provider profile and cannot proceed until cooldown expires.
- Remaining risks: any run depending on `openai-codex` variants will fail until profile cools.
## 2026-02-21T03:13:58Z
- Findings: gateway listening on 127.0.0.1:18789; lane_occupancy activeCount=0 with reason=runnable_tasks_available while worker envelopes repeatedly blocked with reason=policy_pause on T99.
- Actions: patched task_picker pending policy to skip tasks whose details start with "PAUSED:"; auto-claimed two lanes via LANE_AUTO_CLAIM=1 task_picker_idempotent to restore activity.
- Verification: python3 -m py_compile task_picker.py; lane_occupancy_probe shows activeCount=2 (T333,T324) with reason=healthy.
- Risks: any paused tasks missing "PAUSED:" details may still be selected; watch run_task_map for policy_pause events.
- Next: observe 30-minute lane stability and policy_pause absence.
## Run 
- Findings:
  - Gateway and worker checks are runnable via SSH; OpenClaw status

Overview
┌─────────────────┬───────────────────────────────────────────────────────────────────────────────────────────────────┐
│ Item            │ Value                                                                                             │
├─────────────────┼───────────────────────────────────────────────────────────────────────────────────────────────────┤
│ Dashboard       │ http://127.0.0.1:18789/                                                                           │
│ OS              │ macos 15.6 (arm64) · node 24.3.0                                                                  │
│ Tailscale       │ off                                                                                               │
│ Channel         │ stable (default)                                                                                  │
│ Update          │ pnpm · npm latest 2026.2.19-2                                                                     │
│ Gateway         │ local · ws://127.0.0.1:18789 (local loopback) · unreachable (connect failed: connect              │
│                 │ ECONNREFUSED 127.0.0.1:18789)                                                                     │
│ Gateway service │ LaunchAgent not installed                                                                         │
│ Node service    │ LaunchAgent not installed                                                                         │
│ Agents          │ 1 · no bootstraps · sessions 0 · default main active unknown                                      │
│ Memory          │ 0 files · 0 chunks · dirty · sources memory · plugin memory-core · vector unknown · fts ready ·   │
│                 │ cache on (0)                                                                                      │
│ Probes          │ skipped (use --deep)                                                                              │
│ Events          │ none                                                                                              │
│ Heartbeat       │ 30m (main)                                                                                        │
│ Sessions        │ 0 active · default claude-opus-4-6 (200k ctx) · ~/.openclaw/agents/main/sessions/sessions.json    │
└─────────────────┴───────────────────────────────────────────────────────────────────────────────────────────────────┘

Security audit
Summary: 2 critical · 1 warn · 1 info
  CRITICAL Gateway auth missing on loopback
    gateway.bind is loopback but no gateway auth secret is configured. If the Control UI is exposed through a reverse proxy, unauthenticated access is possible.
    Fix: Set gateway.auth (token recommended) or keep the Control UI local-only.
  CRITICAL Browser control has no auth
    Browser control HTTP routes are enabled but no gateway.auth token/password is configured. Any local process (or SSRF to loopback) can call browser control endp…
    Fix: Set gateway.auth.token (recommended) or gateway.auth.password so browser control HTTP routes require authentication. Restarting the gateway will auto-generate gateway.auth.token when browser control is enabled.
  WARN Reverse proxy headers are not trusted
    gateway.bind is loopback and gateway.trustedProxies is empty. If you expose the Control UI through a reverse proxy, configure trusted proxies so local-client c…
    Fix: Set gateway.trustedProxies to your proxy IPs or keep the Control UI local-only.
Full report: openclaw security audit
Deep probe: openclaw security audit --deep

Channels
┌──────────┬─────────┬────────┬───────────────────────────────────────────────────────────────────────────────────────┐
│ Channel  │ Enabled │ State  │ Detail                                                                                │
├──────────┼─────────┼────────┼───────────────────────────────────────────────────────────────────────────────────────┤
└──────────┴─────────┴────────┴───────────────────────────────────────────────────────────────────────────────────────┘

Sessions
┌────────────────────────────────────────────────────────────────────┬──────┬─────────┬──────────────┬────────────────┐
│ Key                                                                │ Kind │ Age     │ Model        │ Tokens         │
├────────────────────────────────────────────────────────────────────┼──────┼─────────┼──────────────┼────────────────┤
│ no sessions yet                                                    │      │         │              │                │
└────────────────────────────────────────────────────────────────────┴──────┴─────────┴──────────────┴────────────────┘

FAQ: https://docs.openclaw.ai/faq
Troubleshooting: https://docs.openclaw.ai/troubleshooting

Next steps:
  Need to share?      openclaw status --all
  Need to debug live? openclaw logs --follow
  Fix reachability first: openclaw gateway probe, ,  all report gateway up on , Task worker cron enabled, and worker job timers scheduled.
  -  returned  and  had recent  outcomes; this is consistent with safe-mode and active-run scheduling behavior rather than process death.
  -  reports  with  around 3.46, and  remains true.
  - Service: LaunchAgent (not loaded)
File logs: /tmp/openclaw/openclaw-2026-02-21.log

Config (cli): ~/.openclaw/openclaw.json (missing)
Config (service): ~/.openclaw/openclaw.json (missing)

Gateway: bind=loopback (127.0.0.1), port=18789 (env/config)
Probe target: ws://127.0.0.1:18789
Dashboard: http://127.0.0.1:18789/
Probe note: Loopback-only gateway; only local clients can connect.

Runtime: unknown (Bad request.
Could not find service "ai.openclaw.gateway" in domain for user gui: 501)



Troubles: run openclaw status
Troubleshooting: https://docs.openclaw.ai/troubleshooting reports config-path mismatch ( vs service  missing), and confirms two Task worker cron lanes plus existing service list.
  - {
  "configPath": "/Users/kas/.openclaw/openclaw.json",
  "agentDir": "/Users/kas/.openclaw/agents/main/agent",
  "defaultModel": "anthropic/claude-opus-4-6",
  "resolvedDefault": "anthropic/claude-opus-4-6",
  "fallbacks": [],
  "imageModel": null,
  "imageFallbacks": [],
  "aliases": {},
  "allowed": [],
  "auth": {
    "storePath": "/Users/kas/.openclaw/agents/main/agent/auth-profiles.json",
    "shellEnvFallback": {
      "enabled": false,
      "appliedKeys": []
    },
    "providersWithOAuth": [],
    "missingProvidersInUse": [
      "anthropic"
    ],
    "providers": [],
    "unusableProfiles": [],
    "oauth": {
      "warnAfterMs": 86400000,
      "profiles": [],
      "providers": [
        {
          "provider": "anthropic",
          "status": "missing",
          "profiles": []
        }
      ]
    }
  }
} shows  still temporarily rate-limit/unusable and no fallback usable model outside provider cooldown.
  - Direct Telegram API probe from remote host:
    -  on configured bot token returned  with JSON body .
    -  with invalid chat id also returned  with same JSON body shape.
    -  with invalid token also returned  with same JSON body.
  - Cron run artifacts still include  summaries in  when provider/model fallback fails (notably / and  cooldown windows).
- Actions:
  - Added checklist item  in AWS checklist to force separation of Telegram transport 404s from model-provider 404-no-body summaries.
  - Updated local run memory and AWS run report with this diagnostic evidence.
- Verification:
  - Python script checks ran successfully (, , , ).
  -  returned .
  - Direct curl GET/POST against Telegram API returned HTTP status + JSON bodies for 404 token/path cases (no empty body observed in this run).
- Remaining risks:
  - Telegram runtime 404 behavior cannot currently be confirmed as provider or token issue only due token likely revoked/reconfigured ( should normally return 200 for active token).
  - Active lane count at zero means throughput remains blocked by runnable backlog gating plus safe-mode critical periods.
  - Gateway  still reports -level issues ( and  noise) and config-path mismatch.
- Next experiment:
  - Rotate or re-check Telegram bot token, then add explicit  smoke in worker telemetry path and re-run  on both worker lanes after the safe-mode window to validate whether 404 summaries disappear.


## Diagnostics Run 2026-02-21T03:48:35Z
- Diagnostics executed: openclaw status/deep, cron status, worker_kick_latest, lane_occupancy_probe, lane_phase4_audit, host_safety_probe, logs snapshot, and direct Telegram API curl checks.
- Findings:
  - Gateway/service healthy and listening on 127.0.0.1:18789. Telegram channel status=OK in `openclaw status --deep` with bot token configured.
  - host_safety now critical (`load_ratio=2.98`) and worker_kick shows many `timeout` outcomes and scheduler `safe_mode_active`; active lanes 0 (`runnable_tasks_available` now), so throughput remains constrained.
  - `worker_kick_latest`/`lane_occupancy_probe` show activeCount=0 and `lastWorkerFinishAgeSec` around 112 at poll time.
  - Direct Telegram API curls: configured token -> getMe 200 with JSON body; invalid chat -> 400 with JSON body; invalid token -> 404 with JSON body `Not Found`.
  - Cron/task run summaries with `404 status code (no body)` are associated with `provider=cerebras`, `model=qwen-3-32b` on orchestrator cron session keys, indicating model/provider path behavior rather than Telegram transport in this sample window.
- Action taken: appended AWS memory and run report entries; marked no code changes beyond read-only diagnostics in this run.
- Next experiment:
  - Keep one run window for safe_mode clearance + 2-worker lane execution and verify whether repeated model 404-no-body summaries persist.


Run 2026-02-21T04:08:46Z:
- Findings: openclaw-gateway user service was in a restart loop because port 18789 was already bound, driving host_safety to CRITICAL and worker_kick safe_mode_active; lane_occupancy activeCount=1 (min=2). Cron run history shows repeated "404 status code (no body)" summaries tied to provider=cerebras/model=qwen-3-32b between 2026-02-21T03:50:47Z and 2026-02-21T04:00:45Z.
- Actions: stabilized gateway to a single systemd-managed process on 127.0.0.1:18789; refreshed host_safety state to clear safe mode; ran worker_kick and manual LANE_AUTO_CLAIM to restore 2 active lanes; implemented run-summary tagging in scripts/task_worker_envelope_guard.py (runSummary/runProvider/runModel/summaryTag) to disambiguate no-body 404s from transport errors.
- Verification: systemctl --user status openclaw-gateway.service shows active/running; ss -ltnp shows single listener on 127.0.0.1:18789; data/safe_mode.json now level=CLEAR; lane_occupancy_probe shows activeCount=2 reason=healthy; run_task_map tail now includes summaryTag=http_404_no_body:cerebras with runProvider/model fields.
- Risks: load1 remains elevated at times; if openai-codex cooldown recurs, fallback behavior may still reintroduce cerebras 404s until R-28 adds non-OpenAI resilience.
- Next experiment: monitor 30-minute window for sustained lane_occupancy>=2 without manual auto-claim, and watch for any telegram_http_404 tags to validate R-30 under real Telegram API errors.

## Investigation Run 2026-02-21T04:31:57Z
- Trigger: user reported intermittent regular codex usage/fallback and `All models failed` after adding card and model routing changes.
- Finding: `openclaw models status --json` now reports `defaultModel=openai-codex/gpt-5.3-codex-spark` and fallback `openai-codex/gpt-5.3-codex`; no regular-codex-first routing configured.
- Finding: direct smoke call `openclaw agent --agent main --message "reply with just: ok"` initially failed with auth-store path `/home/ubuntu/.openclaw/workspace/agents/main/agent/auth-profiles.json` missing; this made both codex entries fail with identical API-key errors.
- Action: copied auth profile file into workspace state dir:
  - `/home/ubuntu/.openclaw/agents/main/agent/auth-profiles.json`
  - `/home/ubuntu/.openclaw/workspace/agents/main/agent/auth-profiles.json`
- Verification:
  - Re-ran `openclaw agent --agent main --message "reply with just: ok" --json` after copy and got status `ok` with `model: gpt-5.3-codex-spark`.
  - Session metadata still shows only spark as selected primary model.
- Remaining risk: no workspace-level auth sync exists for additional agents; repeated manual copies could drift if `openclaw agents add` is run again.
- Follow-up: add a small bootstrap step to mirror auth profiles whenever the workspace agentDir is initialized.

Update 2026-02-21T04:32:12Z:
- Follow-up to prior action: replaced copied static file with symlink so workspace auth store is no longer state-divergent.
  - `/home/ubuntu/.openclaw/workspace/agents/main/agent/auth-profiles.json -> /home/ubuntu/.openclaw/agents/main/agent/auth-profiles.json`
- Re-verified smoke: `openclaw agent --agent main --message "reply with just: ok" --json` continues to return `status: ok` and `model: gpt-5.3-codex-spark`.
- Note: this confirms remaining failures would now indicate true provider/rate-limit/cooldown issues, not workspace auth path resolution.

## Run 2026-02-21T05:11:34Z
- Findings:
  - Worker cron jobs are in workspace state dir; openai-codex cooldowns still causing "All models failed" errors on some runs.
  - worker_cadence_diagnostics was reading /home/ubuntu/.openclaw/cron/runs (stale) instead of /home/ubuntu/.openclaw/workspace/cron/runs.
  - Recent "404 status code (no body)" summaries are tied to provider=cerebras in cron run files and run_task_map summaryTag http_404_no_body:cerebras (not Telegram API).
- Actions:
  - Updated /home/ubuntu/.openclaw/workspace/scripts/worker_cadence_diagnostics.py to honor OPENCLAW_STATE_DIR for cron jobs/runs.
  - Adjusted worker job payload model/fallbacks in /home/ubuntu/.openclaw/workspace/cron/jobs.json and restarted openclaw-gateway; manually ran both worker cron jobs.
  - Reclaimed expired lane leases and re-ran task_picker_idempotent.
- Verification:
  - worker_cadence_diagnostics now reports lastRunAtMs=1771650640796 with stale=false.
  - cron run files show provider/model metadata and 404 summary entries tagged to cerebras.
  - openclaw cron run returned ok/ran=true for both worker jobs.
- Remaining risks:
  - Cross-provider fallbacks appear not to activate when openai-codex is primary (still only openai-codex errors logged).
  - Lane occupancy still activeCount=0 despite runnable_tasks_available.
- Next experiment:
  - Validate fallback routing for worker jobs during openai-codex cooldown; investigate why LANE_AUTO_CLAIM=1 no longer creates active leases and restore 2 active lanes.
Run 2026-02-21T06:04:56Z:
- Findings: lane_occupancy activeCount=0 with runnable_tasks_available; worker_kick outcomes included unknown cron job id; run_task_map tags 404 no body as http_404_no_body:cerebras; gateway logs show no Telegram 404 entries.
- Actions: patched /home/ubuntu/.openclaw/workspace/scripts/worker_kick.py to use workspace cron/jobs.json and set OPENCLAW_STATE_DIR for cron runs; ran lane_phase4_audit --apply to reset in-progress tasks without claims (T324/T333/T483 -> pending); re-ran task_picker_idempotent with LANE_AUTO_CLAIM to claim T333/T324 leases; ran worker_kick to dispatch both worker slots.
- Verification: lane_occupancy_probe shows activeCount=2 (T333,T324) reason=healthy; leases.json shows active lanes; worker_kick_latest shows cron.run outcomes=ran for both job IDs without unknown cron job id.
- Risks: active lanes may drop if lease writer or auto-claim regresses; cerebras 404 no-body remains possible when fallback used.
- Next: monitor 30-minute window for stable active lanes and no unknown cron job id outcomes; continue R-28 fallback resilience work.

## Run 2026-02-21T07:10:51Z
- Findings:
  - lane_occupancy activeCount=0 (runnable_tasks_available) and worker_cadence stale=true; worker_kick outcomes timing out.
  - Gateway health OK with token; cron.run responses in gateway logs taking ~160-170s, which explains CLI/worker_kick timeouts.
  - No recent telegram_http_404 or "404 status code (no body)" entries in last 90m gateway logs; run_task_map summaryTag empty in last 200 rows.
- Actions:
  - lane_phase4_audit --apply reset in-progress without claim (T324/T333 -> pending), LANE_AUTO_CLAIM=1 task_picker_idempotent, worker_kick to restore lanes.
  - Updated worker cron payload models to add non-openai fallbacks (anthropic/cerebras + codex variants) for both worker job IDs.
- Verification:
  - lane_occupancy_probe activeCount=2 reason=healthy.
  - worker_cadence_diagnostics stale=false; lastRunAtMs refreshed.
  - Latest cron run records show provider=openai-codex model=gpt-5.3-codex-spark with ok status.
- Remaining risks:
  - worker_kick still times out due to short CLI timeout vs long cron.run response time.
  - Fallback routing not yet proven under openai-codex cooldown.
- Next experiment:
  - Observe a cooldown window and confirm cron runs record non-openai provider in run files.

## Run 2026-02-21T08:02:49Z
- Findings:
  - host_safety_probe NO_REPLY (clear); lane_occupancy activeCount=2 (T333,T324) but lastWorkerFinishAgeSec=14437; worker_cadence stale=false with runningJobs=1.
  - Cron run logs show "404 status code (no body)" at 2026-02-21T05:07Z on both worker jobs with provider=cerebras (models llama-3.3-70b/qwen-3-32b).
  - Telegram sessions are on gpt-5.3-codex-spark and gateway logs last 2 hours have no 404 entries.
- Actions:
  - Validated worker_kick outcomes for last 30 minutes show no unknown cron job id; marked R-27 done.
- Verification:
  - outcomes.jsonl scan for last 30 minutes returned 0 worker_job_missing/unknown cron job id entries.
  - /home/ubuntu/.openclaw/workspace/cron/runs/*.jsonl shows 404 summaries with provider=cerebras.
  - openclaw sessions list shows telegram keys on gpt-5.3-codex-spark.
- Remaining risks:
  - lane_occupancy lastWorkerFinishAgeSec remains stale; may indicate missing finished worker_envelope events.
- Next experiment:
  - Inspect run_task_map tail for recent finished worker_envelope events and adjust lane_occupancy_probe lastWorkerFinishAtMs if stale persists.
## 2026-02-21T09:02:47Z
- Findings: worker_envelope guard + lane_occupancy probe were reading legacy /home/ubuntu/.openclaw/cron/runs while cron writes in /home/ubuntu/.openclaw/workspace/cron/runs; caused stale lastWorkerFinishAgeSec (~5h) and no recent worker_envelope events.
- Actions: updated task_worker_envelope_guard.py and lane_occupancy_probe.py to use OPENCLAW_STATE_DIR for cron paths; re-ran guard to ingest latest runs.
- Verification: task_worker_envelope_guard --json processed=30 with fresh execId; lane_occupancy_probe lastWorkerFinishAgeSec=94; run_task_map updated with recent worker_envelope entries.
- Telegram 404/no-body check: recent 404 summaries are from cerebras worker runs (provider=cerebras, model=llama-3.3-70b) in workspace cron run files, not Telegram API.
- Remaining risks: historical missing_envelope runtime_error entries for earlier runs; monitor for recurrence post-fix.
- Next experiment: check that lastWorkerFinishAgeSec stays <600s over next hour.

## Run 2026-02-21T10:07:54Z
- Findings:
  - gateway active on 127.0.0.1:18789; lane_occupancy_probe activeCount=1 (minLanes=2) before intervention.
  - Recent run_task_map entries (last 200) included http_404_no_body:cerebras at 2026-02-21T09:02Z on worker jobs; no Telegram 404s found in last 6 hours of gateway logs.
- Actions:
  - Updated /home/ubuntu/.openclaw/workspace/openclaw-config/openclaw.json5: claude/claude-cheap/anthropic-claude aliases now point to OpenAI models.
  - Restarted openclaw-gateway.service.
  - Ran worker_kick to restore lane count.
- Verification:
  - lane_occupancy_probe --json => activeCount=2, reason=healthy (T487/T493).
  - run_task_map last 200 rows => recent_404_count=0.
  - systemctl --user is-active openclaw-gateway.service => active; ss shows 127.0.0.1:18789 listening.
- Remaining risks:
  - Cerebras provider still configured; explicit task contracts could still select it.
  - R-07 lane stability requires 30-minute observation window.
- Next experiment:
  - Monitor run_task_map for any new 404 summaries over the next hour and mark R-07 done if activeCount>=2 persists.
## Run 2026-02-21T11:05:30Z

- Findings
  - lane_occupancy_probe activeCount=0 reason=no_runnable_tasks; worker cadence stale=false.
  - pending_dependency_report: pendingTotal=19, runnablePending=0; deps/split block all pending tasks.
  - 404 no-body summaries are tagged http_404_no_body:cerebras in data/lane-runtime/run_task_map.jsonl (provider=cerebras, qwen-3-32b/llama-3.3-70b).

- Actions
  - Added scripts/pending_dependency_report.py to explain dependency blockers.
  - Logged checklist item R-34 (done).

- Verification
  - pending_dependency_report --json reports pendingTotal=19 runnablePending=0 and top dependency blockers.
  - gateway_degradation_watchdog --dry-run => decision=observe, counts total=1.

- Remaining risks
  - No runnable tasks; active lanes remain 0 until dependencies unblocked.

- Next experiment
  - Unblock one dependency chain (T101/T99/T474/T475) and confirm lane_occupancy activeCount>=2.

## Run 2026-02-21T12:06:24Z

Findings:
- Gateway healthy; lane occupancy was 0 with reason=no_runnable_tasks; task_picker_idempotent returned NO_TASK because pending tasks were blocked by deps/split.
- T464 was stuck but dependency T463 is done, making it the only immediate runnable candidate once reset.
- Recent "404 status code (no body)" tags are from provider=cerebras (llama-3.3-70b) in run_task_map, not Telegram API.

Actions:
- Reset T464 to pending via task_reset_full to restore a runnable task.
- Reset T324 (split child of T190) to pending and auto-claimed with LANE_AUTO_CLAIM.

Verification:
- task_picker_idempotent selected T464 after reset.
- lane_occupancy_probe shows activeCount=2 (T464,T324) with reason=healthy.
- run_task_map tail shows summaryTag=http_404_no_body:cerebras; gateway log has no recent "404 status code" lines.

Remaining risks:
- Runnable pool still thin; lane count may drop after T464/T324 finish.

Next experiment:
- Keep 30-minute lane stability watch; unblock another dependency chain if lanes fall below 2.

[2026-02-21T13:06:22Z] Run: lane starvation recovery
- Findings: runnablePending=0, task_picker NO_TASK, lane_occupancy activeCount=1 (minLanes=2). Recent 404 no-body entries in cron runs were provider=cerebras (llama-3.3-70b).
- Actions: reset T233 + T173 to pending (task_reset_full), reconciled leases via lane_phase4_audit --apply, auto-claimed lanes using LANE_AUTO_CLAIM=1 task_picker_idempotent.
- Verification: lane_occupancy activeCount=2 (T233,T173) reason=healthy; no 404 tags in last 200 run_task_map rows; /tmp/openclaw-gateway.log has no "404 status code" lines.
- Risks: thin runnable pool; T173 depends on CI success and could block.
- Next: monitor 30-minute window; if lanes drop with runnablePending=0, promote next backlog roots or unblock dependency chain.
## 2026-02-21T14:04:31Z
- Findings: gateway active; lane_occupancy below target (1/2) before reset; runnablePending=1; recent 404 no-body summaries are provider=cerebras (not Telegram).
- Actions: reset T173/T233 to pending, ran lane_phase4_audit --apply, re-claimed lanes via LANE_AUTO_CLAIM task_picker_idempotent.
- Verification: lane_occupancy activeCount=2 (T173,T233) reason=healthy; leases show active lane paths.
- Remaining risks: timebox_guard blocks may recur; worker_kick timeouts still appear in outcomes.
- Next experiment: observe 30-minute lane stability and check for any new http_404_no_body entries.
Run 2026-02-21T15:14:10Z:
- Findings: lane_occupancy_probe reported activeCount=0 with reason=no_runnable_tasks; task_picker_idempotent returned NO_TASK because all pending tasks were blocked by deps/split children (notably T173/T324 timebox_guard blocks). run_task_map shows 404 status code (no body) in worker_envelope summaries around 2026-02-21 03:40-04:00 UTC with runProvider=cerebras (qwen-3-32b/llama-3.3-70b).
- Actions: reset T173/T324/T233 to pending (cleared blocker fields), logged TASK_LOG entries; moved T233 from in-progress without lease back to pending; manually auto-claimed T324 + T173 via LANE_AUTO_CLAIM=1 task_picker_idempotent; ran lane_heartbeat to re-establish T173 lease.
- Verification: lane_occupancy_probe now shows activeCount=2 (T324,T173) reason=healthy; leases.json contains active entries for T324 and T173.
- Risks: timebox_guard may re-block T173/T324 if no progress; worker runs may still hit cerebras 404 if sessions regress.
- Next: monitor 30-minute window for activeCount>=2 without manual heartbeat; if 404s recur, re-check session routing/provider defaults for worker cron runs.
[2026-02-21T16:03:40Z] Steward run: Restored 2 active lanes. lane_occupancy was 0 (runnable_tasks_available) with runnablePending=2; ran lane_phase4_audit + LANE_AUTO_CLAIM task_picker_idempotent (T324, T233) and worker_kick. Verified lane_occupancy activeCount=2, safe_mode CLEAR. 404 no-body summaries remain tagged http_404_no_body:cerebras (not Telegram). Next: monitor 30-minute window for sustained >=2 lanes.
[2026-02-21T16:04:47Z] Follow-up: corrected lane oversubscription by resetting T173 and reconciling leases; activeCount back to 2 (T233,T324).

Run 2026-02-21T17:03:46Z:
- Findings: gateway listening on 127.0.0.1:18789; lane_occupancy activeCount=0 (reason=runnable_tasks_available) even though worker cadence stale=false; pending_dependency_report runnablePending=1. run_task_map tail and gateway log show no recent http_404_no_body or telegram_http_404 entries.
- Actions: reset T233 from stuck to pending (task_reset_full --keep-session-files), ran lane_phase4_audit --apply, auto-claimed T233 then T173 to restore 2 lanes.
- Verification: lane_occupancy_probe now shows activeCount=2 (T173,T233) reason=healthy. Latest http_404_no_body entries in run_task_map are tagged summaryTag=http_404_no_body:cerebras with runProvider=cerebras (qwen-3-32b/llama-3.3-70b), not Telegram.
- Risks: runnable backlog still thin; lanes may drop if T173/T233 re-block. Worker_kick timeouts remain in latest outcomes.
- Next experiment: monitor 30-minute window for sustained >=2 lanes without manual intervention; if lanes drop, identify next runnable backlog root or clear dependency chain.
## Run 2026-02-21T17:48:44Z Pairing-store cleanup

Findings:
- Gateway/runtime is using workspace state at `/home/ubuntu/.openclaw/workspace`.
- Legacy `/home/ubuntu/.openclaw/credentials` contained stale Telegram pair store files while workspace approvals were active.

Actions:
- Backed up legacy files to `/home/ubuntu/.openclaw/credentials/.openclaw-legacy-backup/`.
- Re-pointed legacy files as symlinks:
  - `/home/ubuntu/.openclaw/credentials/telegram-pairing.json` -> `/home/ubuntu/.openclaw/workspace/credentials/telegram-pairing.json`
  - `/home/ubuntu/.openclaw/credentials/telegram-allowFrom.json` -> `/home/ubuntu/.openclaw/workspace/credentials/telegram-default-allowFrom.json`

Verification:
- `ls -l` output confirms both legacy paths are symlinks.
- `openclaw pairing list --json telegram` returns no pending requests in both default and explicit workspace state directories.

Remaining risks:
- If a process writes a new legacy state file outside the symlinks, path drift can recur.

Next experiment:
- Add a simple startup/health check that fails fast if legacy pairing files are not symlinks.
