#!/usr/bin/env node
/**
 * Task Executor Daemon
 *
 * Long-running daemon that monitors tasks.json and dispatches agents.
 * Runs as a systemd service (always-on, not cron).
 *
 * Core loop (every 10s):
 *   1. Read tasks.json
 *   2. Dispatch pending tasks (work queue) — spawn openclaw agent CLI
 *   3. Dispatch review tasks (review queue) — spawn openclaw agent CLI
 *   4. Monitor running children — revert on unclean exit
 *   5. Reap hung children that exceed max runtime
 *
 * Concurrency: max 2 total active runs, max 1 per agent type.
 * Retry: max 3 retries per task per phase.
 * Session isolation: each dispatch gets a fresh session (no context bleed).
 */

import { readFileSync, writeFileSync, existsSync, renameSync } from "node:fs";
import { spawn, execFileSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import { appendIncident } from "./incident.mjs";

// --- Config ---
const WORKSPACE = process.env.OPENCLAW_STATE_DIR || `${process.env.HOME}/.openclaw/workspace`;
const TASKS_FILE = `${WORKSPACE}/.taskmaster/tasks/tasks.json`;
const PROMPT_BUILDER = `${WORKSPACE}/scripts/task-prompt-builder.mjs`;
const POLL_INTERVAL_MS = 10_000;
const MAX_CONCURRENT = 2;
const MAX_PER_AGENT = 1;
const MAX_RETRIES = 6;
const MAX_CHILD_RUNTIME_MS = 10 * 60 * 1000; // 10 minutes — kill hung children

// --- Retry backoff ---
// Base delays in ms; doubles each retry, capped at BACKOFF_CAP_MS.
// Rate-limit errors use RATE_LIMIT_MULTIPLIER x the normal delay.
const BACKOFF_BASE_MS = 30_000;         // 30 seconds
const BACKOFF_CAP_MS  = 8 * 60 * 1000; // 8 minutes
const RATE_LIMIT_MULTIPLIER = 3;        // 3x longer for rate-limit errors

function computeRetryAfter(retryCount, isRateLimit) {
  const base = Math.min(BACKOFF_BASE_MS * Math.pow(2, retryCount - 1), BACKOFF_CAP_MS);
  const delay = isRateLimit ? base * RATE_LIMIT_MULTIPLIER : base;
  return new Date(Date.now() + delay).toISOString();
}

// --- Telegram notifications ---
const TELEGRAM_DM_TARGET = "1129753305";
const TELEGRAM_STATUS_GROUP = "-5270769777";
const TELEGRAM_OPS_GROUP = "-1003747485194";

function notifyTelegram(target, msg) {
  try {
    spawn("openclaw", [
      "message", "send",
      "--channel", "telegram",
      "--target", target,
      "--message", msg,
    ], { stdio: "ignore", detached: true }).unref();
  } catch (_) {
    // Never block executor on notification failure
  }
}

function notifyStatus(msg) {
  notifyTelegram(TELEGRAM_STATUS_GROUP, msg);
}

function notifyOps(msg, { critical = false } = {}) {
  notifyTelegram(TELEGRAM_OPS_GROUP, msg);
  if (critical) {
    notifyTelegram(TELEGRAM_DM_TARGET, msg);
  }
}

// --- State ---
/** @type {Map<number, { proc: import("child_process").ChildProcess, taskId: number, agentId: string, runPhase: string, startedAt: number }>} */
const activeRuns = new Map();

// --- Helpers ---
function log(msg) {
  const ts = new Date().toISOString();
  process.stderr.write(`[${ts}] ${msg}\n`);
}

function loadTasks() {
  try {
    if (!existsSync(TASKS_FILE)) return { data: { master: { tasks: [] } }, tasks: [] };
    const raw = readFileSync(TASKS_FILE, "utf-8");
    const data = JSON.parse(raw);
    if (Array.isArray(data)) {
      return { data, tasks: data };
    }
    const tasks = data.master?.tasks || [];
    return { data, tasks };
  } catch (err) {
    log(`Error loading tasks: ${err.message}`);
    return { data: { master: { tasks: [] } }, tasks: [] };
  }
}

function saveTasksAtomic(data) {
  const tmp = TASKS_FILE + ".tmp";
  writeFileSync(tmp, JSON.stringify(data, null, 2) + "\n");
  renameSync(tmp, TASKS_FILE);
}

function updateTaskInPlace(taskId, updater) {
  const { data, tasks } = loadTasks();
  const task = tasks.find((t) => t.id === taskId);
  if (!task) {
    log(`Task ${taskId} not found for update`);
    return;
  }
  updater(task);
  task.updatedAt = new Date().toISOString();
  if (!Array.isArray(data)) {
    data.master.tasks = tasks;
  }
  saveTasksAtomic(data);
}

function buildPrompt(taskId, mode) {
  try {
    const output = execFileSync("node", [PROMPT_BUILDER, "--task-id", String(taskId), "--mode", mode], {
      encoding: "utf-8",
      timeout: 10_000,
      env: { ...process.env, OPENCLAW_STATE_DIR: WORKSPACE },
    });
    return output;
  } catch (err) {
    log(`Error building prompt for task ${taskId}: ${err.message}`);
    return null;
  }
}

function countActiveByAgent(agentId) {
  let count = 0;
  for (const run of activeRuns.values()) {
    if (run.agentId === agentId) count++;
  }
  return count;
}

function resolveReviewerForReview(task) {
  const explicitReviewer = task.reviewer ? String(task.reviewer) : null;
  const hasExplicitReviewAssignment = explicitReviewer && explicitReviewer !== "hermes";
  const fallbackReviewer = "hermes";

  const assignee = String(task.assignee || "").toLowerCase();
  const routeMap = {
    coder: "analyst",
    analyst: "hermes",
  };

  // Cross-agent routing applies only to the default/hermes reviewer path.
  if (!hasExplicitReviewAssignment && routeMap[assignee]) {
    return {
      reviewer: routeMap[assignee],
      source: explicitReviewer || fallbackReviewer,
      reason: `Cross-agent routing from ${assignee} -> ${routeMap[assignee]}`,
      applied: true,
    };
  }

  return {
    reviewer: explicitReviewer || fallbackReviewer,
    source: explicitReviewer || fallbackReviewer,
    reason: explicitReviewer ? "Explicit reviewer assignment" : "Fallback default reviewer",
    applied: false,
  };
}

function dispatchAgent(task, runPhase) {
  const resolvedReviewer = runPhase === "review" ? resolveReviewerForReview(task) : null;
  const agentId = runPhase === "review" ? resolvedReviewer.reviewer : (task.assignee || "coder");
  const prompt = buildPrompt(task.id, runPhase === "review" ? "review" : "work");

  if (!prompt) {
    log(`Skipping task ${task.id}: prompt build failed`);
    appendIncident({
      severity: "warning",
      category: "config-error",
      summary: `Prompt build failed for T${task.id}`,
      source: "task-executor",
      context: { task_id: task.id, agent: agentId, phase: runPhase },
    });
    return;
  }

  // Fresh session per dispatch — prevents context bleed between tasks
  const sessionId = randomUUID();

  log(`Dispatching T${task.id} \u2192 ${agentId} (phase: ${runPhase}, session: ${sessionId.slice(0, 8)})`);

  // Mark task in-progress before spawning
  updateTaskInPlace(task.id, (t) => {
    t.status = "in-progress";
    if (!t.metadata) t.metadata = {};
    t.metadata.runPhase = runPhase;
    t.metadata.lastDispatchedAt = new Date().toISOString();
    t.metadata.dispatchedBy = "task-executor";
    t.metadata.sessionId = sessionId;
    if (runPhase === "review" && resolvedReviewer) {
      t.metadata.reviewRouting = {
        applied: resolvedReviewer.applied,
        sourceReviewer: resolvedReviewer.source,
        routedTo: resolvedReviewer.reviewer,
        reason: resolvedReviewer.reason,
      };
    }
  });

  // Notify Telegram
  const shortTitle = (task.title || "").slice(0, 60);
  const phaseLabel = runPhase === "review" ? "\ud83d\udd0d Review" : "\u2699\ufe0f Start";
  notifyStatus(`${phaseLabel} T${task.id} \u2192 ${agentId}\n${shortTitle}`);

  const proc = spawn("openclaw", [
    "agent",
    "--agent", agentId,
    "--session-id", sessionId,
    "-m", prompt,
    "--json",
  ], {
    stdio: ["ignore", "pipe", "pipe"],
    env: { ...process.env },
  });

  let stdout = "";
  let stderr = "";

  proc.stdout.on("data", (chunk) => { stdout += chunk.toString(); });
  proc.stderr.on("data", (chunk) => { stderr += chunk.toString(); });

  const run = {
    proc,
    taskId: task.id,
    agentId,
    runPhase,
    startedAt: Date.now(),
  };

  activeRuns.set(task.id, run);

  proc.on("exit", (code, signal) => {
    activeRuns.delete(task.id);
    handleChildExit(task.id, runPhase, code, signal, stdout, stderr);
  });

  proc.on("error", (err) => {
    activeRuns.delete(task.id);
    log(`Process error for T${task.id}: ${err.message}`);
    handleChildExit(task.id, runPhase, 1, null, "", err.message);
  });
}

function handleChildExit(taskId, runPhase, exitCode, signal, stdout, stderr) {
  log(`Child exited for T${taskId}: code=${exitCode} signal=${signal}`);

  if (stderr) {
    const truncated = stderr.length > 500 ? stderr.slice(-500) : stderr;
    log(`  stderr (last 500): ${truncated}`);
  }

  // Re-read the task to check if the agent changed its status
  const { tasks } = loadTasks();
  const task = tasks.find((t) => t.id === taskId);
  if (!task) {
    log(`Task ${taskId} vanished after child exit`);
    return;
  }

  const currentStatus = task.status;

  // If the agent changed the status (review, blocked, done), leave it
  if (currentStatus === "review" || currentStatus === "blocked" || currentStatus === "done") {
    log(`T${taskId} agent set status to '${currentStatus}' \u2014 leaving it`);
    const exitTitle = (task.title || "").slice(0, 60);
    const statusEmoji = { done: "\u2705", review: "\ud83d\udd0d", blocked: "\ud83d\udeab" };
    const emoji = statusEmoji[currentStatus] || "\ud83d\udccc";
    notifyStatus(`${emoji} T${taskId}: ${currentStatus}\n${exitTitle}`);
    return;
  }

  // Detect specific failure modes from stderr
  const isRateLimit = /rate.?limit|429|too many requests/i.test(stderr);
  const isContextOverflow = /context.?(length|window|overflow|limit)|max.?tokens/i.test(stderr);

  // Emit incident for the crash/failure
  let crashIncId = null;
  if (isRateLimit) {
    crashIncId = appendIncident({
      severity: "warning",
      category: "rate-limit",
      summary: `Rate limit detected for T${taskId}`,
      source: "task-executor",
      detail: stderr.slice(-500),
      context: { task_id: taskId, phase: runPhase, exit_code: exitCode },
    });
  } else if (isContextOverflow) {
    crashIncId = appendIncident({
      severity: "warning",
      category: "context-overflow",
      summary: `Context overflow for T${taskId}`,
      source: "task-executor",
      detail: stderr.slice(-500),
      context: { task_id: taskId, phase: runPhase, exit_code: exitCode },
    });
  } else if (signal === "SIGKILL" || signal === "SIGTERM") {
    crashIncId = appendIncident({
      severity: "error",
      category: "agent-timeout",
      summary: `Agent killed (${signal}) for T${taskId}`,
      source: "task-executor",
      context: { task_id: taskId, phase: runPhase, signal },
    });
  } else if (exitCode !== 0) {
    crashIncId = appendIncident({
      severity: "error",
      category: "agent-crash",
      summary: `Agent exited ${exitCode} for T${taskId}`,
      source: "task-executor",
      detail: stderr.slice(-500),
      context: { task_id: taskId, phase: runPhase, exit_code: exitCode },
    });
  }

  // Still in-progress — agent didn't transition, revert
  const retryCount = (task.metadata?.retryCount || 0) + 1;

  if (retryCount > MAX_RETRIES) {
    log(`T${taskId} exceeded max retries (${MAX_RETRIES}) \u2014 marking blocked`);
    appendIncident({
      severity: "error",
      category: "retry-exhausted",
      summary: `T${taskId} exceeded ${MAX_RETRIES} retries \u2014 blocked`,
      source: "task-executor",
      parent_id: crashIncId,
      context: { task_id: taskId, phase: runPhase, retry_count: retryCount, exit_code: exitCode },
    });
    updateTaskInPlace(taskId, (t) => {
      t.status = "blocked";
      if (!t.metadata) t.metadata = {};
      t.metadata.retryCount = retryCount;
      t.metadata.blockerReason = `Max retries exceeded (${MAX_RETRIES}). Last exit: code=${exitCode}`;
    });
    const blockedTitle = (task.title || "").slice(0, 60);
    notifyStatus(`\ud83d\udeab T${taskId} BLOCKED (${MAX_RETRIES} retries exhausted)\n${blockedTitle}`);
    return;
  }

  // Revert to previous phase with exponential backoff
  const revertStatus = runPhase === "review" ? "review" : "pending";
  const isRateLimitRetry = /rate.?limit|cooldown|throttl|429/i.test(stderr);
  const retryAfter = computeRetryAfter(retryCount, isRateLimitRetry);
  const delaySec = Math.round((new Date(retryAfter).getTime() - Date.now()) / 1000);
  log(`T${taskId} reverting to '${revertStatus}' (retry ${retryCount}/${MAX_RETRIES}, backoff ${delaySec}s${isRateLimitRetry ? " [rate-limit]" : ""})`);

  updateTaskInPlace(taskId, (t) => {
    t.status = revertStatus;
    if (!t.metadata) t.metadata = {};
    t.metadata.retryCount = retryCount;
    t.metadata.lastRevertAt = new Date().toISOString();
    t.metadata.lastExitCode = exitCode;
    t.metadata.retryAfter = retryAfter;
    if (isRateLimitRetry) t.metadata.lastErrorType = "rate_limit";
  });
}

// --- Main Loop ---
function tick() {
  // Reap hung children that exceeded max runtime
  const now = Date.now();
  for (const [taskId, run] of activeRuns) {
    const elapsed = now - run.startedAt;
    if (elapsed > MAX_CHILD_RUNTIME_MS) {
      log(`T${taskId} exceeded max runtime (${Math.round(elapsed / 60000)}m) \u2014 killing pid ${run.proc.pid}`);
      run.proc.kill("SIGKILL");
      notifyOps(`⏰ T${taskId} killed (>${Math.round(MAX_CHILD_RUNTIME_MS / 60000)}m timeout)\nAgent: ${run.agentId}`);
    }
  }

  const totalActive = activeRuns.size;

  // Skip if at capacity
  if (totalActive >= MAX_CONCURRENT) return;

  const { tasks } = loadTasks();

  // 1. Dispatch pending tasks (work queue)
  const nowISO = new Date().toISOString();

  const pendingWork = tasks.filter((t) =>
    t.status === "pending" &&
    t.assignee &&
    (t.priority || "medium") !== "backlog" &&
    !activeRuns.has(t.id) &&
    (!t.metadata?.retryAfter || t.metadata.retryAfter <= nowISO)
  );

  // Sort by priority: critical > high > medium > low
  const priorityOrder = { critical: 0, high: 1, medium: 2, low: 3 };
  pendingWork.sort((a, b) => (priorityOrder[a.priority] ?? 2) - (priorityOrder[b.priority] ?? 2));

  for (const task of pendingWork) {
    if (activeRuns.size >= MAX_CONCURRENT) break;
    const agentId = task.assignee;
    if (countActiveByAgent(agentId) >= MAX_PER_AGENT) continue;
    dispatchAgent(task, "work");
  }

  // 2. Dispatch review tasks (review queue)
  const pendingReview = tasks.filter((t) =>
    t.status === "review" &&
    !activeRuns.has(t.id) &&
    (!t.metadata?.retryAfter || t.metadata.retryAfter <= nowISO)
  );

  for (const task of pendingReview) {
    if (activeRuns.size >= MAX_CONCURRENT) break;
    const reviewerId = resolveReviewerForReview(task).reviewer;
    if (countActiveByAgent(reviewerId) >= MAX_PER_AGENT) continue;
    dispatchAgent(task, "review");
  }
}

// --- Graceful Shutdown ---
function shutdown(sig) {
  log(`Received ${sig}, shutting down...`);
  for (const [taskId, run] of activeRuns) {
    log(`Killing child for T${taskId} (pid ${run.proc.pid})`);
    run.proc.kill("SIGTERM");
  }
  // Give children 5s to exit, then force
  setTimeout(() => {
    for (const [taskId, run] of activeRuns) {
      log(`Force-killing child for T${taskId}`);
      run.proc.kill("SIGKILL");
    }
    process.exit(0);
  }, 5000);
}

process.on("SIGTERM", () => shutdown("SIGTERM"));
process.on("SIGINT", () => shutdown("SIGINT"));

// --- Start ---
log("Task executor daemon starting");
log(`Workspace: ${WORKSPACE}`);
log(`Tasks file: ${TASKS_FILE}`);
log(`Max concurrent: ${MAX_CONCURRENT}, Max per agent: ${MAX_PER_AGENT}`);
log(`Poll interval: ${POLL_INTERVAL_MS}ms`);

// Initial tick
tick();

// Main loop
setInterval(tick, POLL_INTERVAL_MS);
