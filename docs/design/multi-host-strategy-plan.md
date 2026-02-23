# Multi-host strategy plan (T144)

## Goal
Scale workloads beyond a single 2-vCPU host without cross-task interference, while keeping deterministic worker behavior.

## Proposed host roles

1. **Orchestrator host (current Hermes AWS)**
   - Keep as control plane: OpenClaw gateway, task worker, cron scheduler, dashboard.
   - Run only light deterministic jobs and coordination tasks.

2. **Build/CI helper host**
   - Offload heavy repo work (forge test matrix, long build/test jobs, log-heavy CI diagnostics).
   - Triggered by explicit worker tasks; returns artifacts/summaries only.

3. **Research/analysis helper host**
   - Offload long read-only research and document synthesis.
   - Suitable for sub-agent fan-out under strict read-only policy.

## Workload placement policy

- **Stay on orchestrator:** task selection, task state writes, TASK_LOG/5WHY/DECISIONS writes, cron health checks.
- **Move to helper hosts:** heavy compute, long-running test suites, large log processing, parallel research >2 minutes.
- **Never parallelize writes to shared task state files.**

## Tailscale + access pattern

- Use Tailscale node-to-node access for control traffic.
- Keep public ingress minimal (SSH restricted CIDRs only; app ports private via Tailscale/proxy).
- Maintain per-host service allowlist and explicit outbound dependency list.

## Deployment pattern (incremental)

1. Baseline orchestrator-only (current state)
2. Add one helper host (research or CI) and validate one delegated workflow end-to-end.
3. Add second helper host only after observing stable queue latency and no state corruption.

## Observability requirements before scale-up

- Per-host: CPU load, memory headroom, disk usage, job timeout rate.
- Queue metrics: task start latency, completion latency, retries/timeouts.
- Safety metrics: safe-mode state changes, repeated blocker signatures.

## Host inventory v0 (deterministic)

| Host | Role | Allowed job classes | Forbidden classes |
| --- | --- | --- | --- |
| `hermes-orchestrator` | Control plane + single writer | task selection, cron scheduling, task state writes, notifications, lightweight checks | heavy builds/tests, long log mining |
| `hermes-ci-1` | Build/CI helper | forge build/test, CI log triage, artifact packaging | any write to tasks.json/TASK_LOG/5WHY/DECISIONS |
| `hermes-research-1` | Research helper | read-only repo/docs analysis, design memos, diff drafting text | shell-side deploy/restart actions, external messaging |

## Delegated-task handoff contract (parent -> helper -> parent)

1. **Parent creates assignment packet** (task id, scope, constraints, expected artifact paths, timeout budget).
2. **Helper executes read-only workload** and writes only to host-local artifact path.
3. **Helper emits completion payload** with:
   - 5–10 line summary
   - unified diff text if code proposal exists
   - explicit parent next steps
4. **Parent verifies artifacts + acceptance checks** and then decides state transition in `tasks.json`.
5. **Parent appends TASK_LOG evidence** (artifact path + verification command + result).

### Assignment packet schema (minimum)

- `taskId`
- `jobClass` (`ci` | `research`)
- `inputRefs` (repo path/docs/query)
- `constraints` (no shared-state writes, no external messages)
- `expectedOutputs` (file paths + format)
- `timeoutMinutes`
- `acceptanceCheck` (deterministic command)

## Immediate next actions

1. Pilot one delegated CI-heavy task using `hermes-ci-1` with artifact verification in parent.
2. Pilot one delegated research task using `hermes-research-1` and merge findings in parent.
3. Track queue latency + timeout deltas for 24h after pilots.
4. Record go/no-go criteria for increasing parallelism caps beyond 2.
