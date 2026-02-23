# Reliability Improvement Checklist

- ID: R-01
  Status: done
  Owner: reliability-steward
  Item: Remove unavailable Anthropic model aliases from gateway config
  Acceptance: No "Unknown model: anthropic/claude-3-7-sonnet" errors after restart
  Next action: Monitor next worker run for clean status

- ID: R-02
  Status: pending
  Owner: reliability-steward
  Item: Eliminate task worker "taskmaster/apply_patch command not found" errors
  Acceptance: Task worker runs complete without missing-command errors for 3 consecutive runs
  Next action: Identify which task payloads invoke taskmaster/apply_patch and adjust PATH or replace with scripts

- ID: R-03
  Status: done
  Owner: reliability-steward
  Item: Resolve Telegram getUpdates 409 conflict (multiple bot instances)
  Acceptance: No 409 conflicts in gateway logs for 30 minutes
  Next action: Monitor gateway logs daily for 409 recurrence

- ID: R-04
  Status: done
  Owner: reliability-steward
  Item: Reduce Voyage embeddings 429 rate-limit failures
  Acceptance: Memory sync search succeeds without 429 for 1 hour
  Next action: Keep daily watch on gateway logs for 429 recurrence; no immediate config rollback

- ID: R-05
  Status: done
  Owner: reliability-steward
  Item: Wire lane occupancy probe into cron check + alert routing
  Acceptance: lane_occupancy_probe reads current lease schema and cron guard runs successfully
  Next action: Keep alert noise low by suppressing no_runnable_tasks alerts (implemented)

- ID: R-06
  Status: done
  Owner: reliability-steward
  Item: Stabilize WhatsApp personal listener service (unit fix + autorestart)
  Acceptance: Service remains active for 30 minutes with no disconnects; no StartLimitIntervalSec warnings
  Next action: Monitor for any future disconnects; no immediate action
- ID: R-07
  Status: in-progress
  Owner: reliability-steward
  Item: Restore runnable-task pool so worker can keep 2 active lanes
  Acceptance: task_picker_idempotent selects runnable tasks (not NO_TASK) and lane occupancy reaches >=2 for 30 minutes
  Next action: 2026-02-21T17:02Z reset T233->pending and auto-claimed T233/T173; monitor 30-minute window for sustained >=2 without manual intervention; investigate if timebox_guard re-blocks.

- ID: R-08
  Status: done
  Owner: reliability-steward
  Item: Fix latest-runs dashboard dedupe when worker reuses runId
  Acceptance: /api/runs/latest shows multiple recent worker_envelope rows even when runId repeats
  Next action: Evaluate task-scoped latest-runs grouping to avoid collapsing long reused runId timelines

- ID: R-09
  Status: done
  Owner: reliability-steward
  Item: Add worker-kick acceptance telemetry (kick attempt -> cron.run outcome)
  Acceptance: Each 30s kick records outcome {ran|already-running|not-due|timeout|error} with timestamps and appears in dashboard
  Next action: Keep outcome taxonomy stable for downstream alerting and SLO reporting


- ID: R-10
  Status: done
  Owner: reliability-steward
  Item: Investigate blocked-task spike (2026-02-20 afternoon UTC)
  Acceptance: Root cause identified with evidence trail (TASK_LOG + run_task_map + guard state)
  Next action: Implement prevention so requires_retriage tasks are not reselected and reblocked repeatedly

- ID: R-11
  Status: in-progress
  Owner: reliability-steward
  Item: Prevent no-good-reason task give-up loops (retriage + mismatch)
  Acceptance: Over 60 minutes, no new runtime_error_escalated from task_id_mismatch and no repeated requires_retriage normalize->blocked churn
  Next action: Validate post-R13 60-minute window and mark done when mismatch churn remains zero

- ID: R-12
  Status: done
  Owner: reliability-steward
  Item: Fix Telegram/main session model routing stuck on Cerebras difficulty alias
  Acceptance: agent runs for session keys `agent:orchestrator:main` and `agent:orchestrator:telegram:direct:1129753305` return `OK` (no 404)
  Next action: Add one-shot stale-session migration for any remaining `modelProvider=cerebras` sessions if 404 recurs

- ID: R-15
  Status: done
  Owner: reliability-steward
  Item: Add worker run recency to lane occupancy probe output
  Acceptance: lane_occupancy_probe --json includes lastWorkerFinishAtMs/lastWorkerFinishAgeSec
  Next action: Use fields to correlate lane gaps with worker-run staleness

- ID: R-13
  Status: done
  Owner: reliability-steward
  Item: Eliminate false task_id_mismatch from mixed session contract extraction
  Acceptance: For active worker session, contract extraction returns assistant-envelope task pairing (selectedTaskId matches envelope taskId)
  Next action: Monitor next 60 minutes for no new mismatch churn caused by toolResult shadow selections

- ID: R-14
  Status: done
  Owner: reliability-steward
  Item: Normalize stale stuck metadata on non-stuck split parents
  Acceptance: Parent yield + auto-claim paths clear stuckReason/stuckAtMs; T147 shows pending with null stuck fields
  Next action: Keep metadata normalization in transition paths; avoid manual cleanup unless legacy records remain

- ID: R-16
  Status: done
  Owner: reliability-steward
  Item: Auto-recover Task worker from context-overflow session loops
  Acceptance: Overflow runs trigger worker_session_reset and subsequent worker runs continue without context_length_exceeded
  Next action: Monitor 60 minutes for recurrence; if overflow returns, add restart cooldown hook in guard


- ID: R-17
  Status: done
  Owner: reliability-steward
  Item: Enforce lane cap during auto-claim to prevent >2 active lanes
  Acceptance: task_picker auto-claim refuses when active leases >= WORKER_KICK_TARGET_LANES and dashboard shows <=2 active lanes after reconcile
  Next action: Monitor next 30 minutes for no auto-claim oversubscription

- ID: R-18
  Status: done
  Owner: reliability-steward
  Item: Release lane claims when tasks reach terminal status
  Acceptance: done/blocked/backlog tasks do not retain active leases; lane audit can reclaim any residual terminal-status claims
  Next action: Monitor 30 minutes for no `claim_on_terminal_status` mismatches

- ID: R-19
  Status: in-progress
  Owner: reliability-steward
  Item: Reduce blocker churn with deterministic preflight ordering before auto-claim (no pending skip)
  Acceptance: Pending tasks remain pickable while known-precondition failures are deprioritized, and blocked transitions for known preconditions trend down over a 60-minute window
  Next action: Measure 60-minute before/after blocked-rate delta for known preconditions now that ordering penalties are live

- ID: R-20
  Status: done
  Owner: reliability-steward
  Item: Split Task worker into two isolated worker job slots
  Acceptance: cron/jobs.json has Task worker + Task worker lane-2; run_task_map worker_envelope events include both workerJobId values with distinct sessionIds
  Next action: Keep both slot jobs enabled; monitor lane_occupancy_probe for activeCount>=2

- ID: R-21
  Status: in-progress
  Owner: reliability-steward
  Item: Validate true overlap execution for dual worker slots
  Acceptance: At least one overlap window where worker run intervals from slot-1 and slot-2 intersect (runAtMs/endAtMs evidence)
  Next action: No overlap in last 60m (0/49). Consider moving slot-2 launcher off cron service lock path if still serialized after another window

- ID: R-22
  Status: done
  Owner: reliability-steward
  Item: Tighten worker prompt to require escalation ladder before blocked
  Acceptance: Both worker cron jobs include contract v3 prompt with required A/B attempt ladder and blocked rarity rules
  Next action: Monitor next blocked envelopes for evidence of A/B attempt summaries before blocked transitions

- ID: R-23
  Status: done
  Owner: reliability-steward
  Item: Switch stuck policy from wall-clock age to no-progress age
  Acceptance: task_timebox_guard computes last meaningful progress and only marks stuck after no_progress exceeds threshold
  Next action: Watch first 60-minute window to confirm reduced false stuck transitions on actively progressing tasks

- ID: R-24
  Status: done
  Owner: reliability-steward
  Item: Dedupe repeated blocked/stuck notifications by reason window
  Acceptance: task_transition_notifier suppresses duplicate BLOCKED/STUCK alerts per task+reason within configurable dedupe window
  Next action: Verify notify events show suppressed=true entries instead of repeated sends during blocker loops

- ID: R-25
  Status: done
  Owner: reliability-steward
  Item: Prevent cross-run task misbinding in worker envelope guard
  Acceptance: For known misrouted run summaries (SELECTED_TASK T455/T479/T400), guard resolves taskId to selected task for that run rather than stale T454 from another run
  Next action: Monitor next 60 minutes for absence of mismatched run-summary task vs worker_envelope task mapping

- ID: R-26
  Status: done
  Owner: reliability-steward
  Item: Add worker_kick latest-outcomes helper for ops visibility
  Acceptance: worker_kick_latest.py returns recent outcomes with lane snapshots
  Next action: Wire into routine health checks and dashboard if needed
- ID: R-27
  Status: done
  Owner: reliability-steward
  Item: Avoid worker_job_missing kick errors when jobs.json is mid-write
  Acceptance: No worker_job_missing entries in worker_kick outcomes for 30 minutes
  Next action: Continue to watch outcomes.jsonl for regressions; none in last 30 minutes

- ID: R-28
  Status: in-progress
  Owner: reliability-steward
  Item: Add non-OpenAI fallback/auth resiliency for Telegram/main and task lanes
  Acceptance: when one `openai-codex` auth profile is in cooldown, lane/manual runs still succeed via configured fallback provider without waiting for cooldown expiry
  Next action: Validate fallbacks by observing cron run provider != openai-codex during a cooldown (check /home/ubuntu/.openclaw/workspace/cron/runs/*.jsonl provider/model fields); adjust routing if still pinned to openai-codex

- ID: R-29
  Status: done
  Owner: reliability-steward
  Item: Skip pending tasks with explicit PAUSED details (policy pause) in picker
  Acceptance: task_picker does not select tasks whose details start with PAUSED; worker no longer emits policy_pause blocks for those tasks
  Next action: Watch run_task_map for policy_pause events; if any recur, ensure pause control is reflected in task details or control file

- ID: R-30
  Status: done
  Owner: reliability-steward
  Item: Isolate Telegram transport 404 no-body source from task-run telemetry
  Acceptance: Telegram task-run summaries distinguish between transport-level Telegram API failures and provider/model failures; sustained Telegram API 404s do not appear as no body transport errors
  Next action: Monitor for any Telegram API 404s and confirm summaryTag=telegram_http_404.

- ID: R-31
  Status: done
  Owner: reliability-steward
  Item: Sync workspace auth store for openai-codex profile
  Acceptance: `/home/ubuntu/.openclaw/workspace/agents/main/agent/auth-profiles.json` exists and workspace-driven runs authenticate without "No API key found" errors
  Next action: Re-check task runs for another 60 minutes; if new errors recur, automate workspace/auth-store sync for any moved/renamed agents

- ID: R-32
  Status: done
  Owner: reliability-steward
  Item: Align worker cadence diagnostics with OPENCLAW_STATE_DIR cron paths
  Acceptance: worker_cadence_diagnostics reads /home/ubuntu/.openclaw/workspace/cron/runs and reports fresh lastRunAtMs
  Next action: None

- ID: R-33
  Status: done
  Owner: reliability-steward
  Item: Align worker envelope guard + lane occupancy probe with OPENCLAW_STATE_DIR cron paths
  Acceptance: task_worker_envelope_guard processes workspace cron run files and lane_occupancy_probe lastWorkerFinishAgeSec reflects recent runs
  Next action: Monitor next 60 minutes for non-stale worker_envelope cadence data

- ID: R-34
  Status: done
  Owner: reliability-steward
  Item: Add pending dependency report to explain why no runnable tasks exist
  Acceptance: Script outputs pending totals, runnable count, and top dependency blockers
  Next action: Use report to decide which dependency chain to unblock next

- ID: R-35
  Status: in-progress
  Owner: reliability-steward
  Item: When runnable backlog is empty, promote two dependency-root backlog tasks to pending and auto-claim lanes
  Acceptance: If runnablePending=0, steward can promote two backlog tasks (deps done, no blockers) to pending and lane_occupancy shows activeCount>=2 within 10 minutes
  Next action: Monitor next 30 minutes; if activeCount drops again with runnablePending=0, identify next backlog roots to promote or add dependency-unblock plan
- ID: R-36
  Status: done
  Owner: reliability-steward
  Item: Deduplicate Telegram pairing stores between legacy and workspace state dirs
  Acceptance: both legacy `/home/ubuntu/.openclaw/credentials/telegram-allowFrom.json` and `telegram-pairing.json` resolve to `/home/ubuntu/.openclaw/workspace/credentials/telegram-default-allowFrom.json` and `telegram-pairing.json` so approvals stay consistent across state-directory modes
  Next action: Monitor pairing behavior across restarts; if drift appears, regenerate these symlinks during bootstrap
