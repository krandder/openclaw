#!/usr/bin/env node
/**
 * Task Executor Daemon
 *
 * Long-running daemon that monitors tasks.json and dispatches agents.
 * Runs as a systemd service (always-on, not cron).
 *
 * Core loop (every 10s):
 *   1. Refresh model health snapshot
 *   2. Reconcile orphaned in-progress tasks
 *   3. Dispatch work queue (pending + changes-requested)
 *   4. Dispatch review queue (agent review + human review notifications)
 *   5. Reap hung children that exceed max runtime
 *
 * Concurrency: max 2 total active runs, max 1 per agent type.
 * Retry: max 6 retries per task phase (rate-limit retries do not consume retry budget).
 * Session isolation: each dispatch gets a fresh session (no context bleed).
 */

import {
  readFileSync,
  writeFileSync,
  existsSync,
  renameSync,
  appendFileSync,
  mkdirSync,
  unlinkSync,
} from "node:fs";
import { spawn, execFileSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import { appendIncident } from "./incident.mjs";

// --- Config ---
const WORKSPACE = process.env.OPENCLAW_STATE_DIR || `${process.env.HOME}/.openclaw/workspace`;
const TASKS_FILE = `${WORKSPACE}/.taskmaster/tasks/tasks.json`;
const PROMPT_BUILDER = `${WORKSPACE}/scripts/task-prompt-builder.mjs`;
const MODEL_HEALTH_TRACKER = `${WORKSPACE}/scripts/model_health_tracker.py`;
const MODEL_HEALTH_FILE = `${WORKSPACE}/data/task-dashboard/model_health.json`;
const EXECUTOR_RUNTIME_FILE = `${WORKSPACE}/data/task-dashboard/executor_runtime.json`;
const EXECUTOR_OUTCOME_LOG = `${WORKSPACE}/data/task-dashboard/executor_outcomes.jsonl`;
const HUMANS_FILE = `${WORKSPACE}/agents/humans.json`;
const LOCK_FILE = `${WORKSPACE}/data/task-dashboard/task-executor.lock`;

const POLL_INTERVAL_MS = 10_000;
const MAX_CONCURRENT = 2;
const MAX_PER_AGENT = 1;
const MAX_RETRIES = 6;
const MAX_CHILD_RUNTIME_MS = 10 * 60 * 1000; // 10 minutes
const ORPHAN_STALE_MS = 20 * 60 * 1000; // 20 minutes
const HUMAN_REVIEW_REMINDER_MS = 60 * 60 * 1000; // 60 minutes
const MODEL_HEALTH_REFRESH_MS = 120 * 1000; // 120 seconds

// --- Retry backoff ---
const BACKOFF_BASE_MS = 30_000; // 30 seconds
const BACKOFF_CAP_MS = 8 * 60 * 1000; // 8 minutes
const RATE_LIMIT_MULTIPLIER = 3; // 3x longer for rate-limit errors

function computeRetryAfter(retryCount, isRateLimit) {
  const normalizedRetries = Math.max(1, Number(retryCount) || 1);
  const base = Math.min(BACKOFF_BASE_MS * Math.pow(2, normalizedRetries - 1), BACKOFF_CAP_MS);
  const delay = isRateLimit ? base * RATE_LIMIT_MULTIPLIER : base;
  return new Date(Date.now() + delay).toISOString();
}

// --- Telegram notifications ---
const TELEGRAM_DM_TARGET = "1129753305";
const TELEGRAM_STATUS_GROUP = "-5270769777";
const TELEGRAM_OPS_GROUP = "-1003747485194";

function notifyTelegram(target, msg, account = null) {
  try {
    const args = [
      "message", "send",
      "--channel", "telegram",
      "--target", target,
      "--message", msg,
    ];
    if (account) {
      args.push("--account", account);
    }
    spawn("openclaw", args, { stdio: "ignore", detached: true }).unref();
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
let lastModelRefreshAt = 0;
let runtimeState = loadRuntimeState();

// --- Helpers ---
function log(msg) {
  const ts = new Date().toISOString();
  process.stderr.write(`[${ts}] ${msg}\n`);
}

function parentDir(path) {
  return path.replace(/\/[^/]+$/, "") || ".";
}

function ensureParentDir(path) {
  try {
    mkdirSync(parentDir(path), { recursive: true });
  } catch (_) {
    // best effort
  }
}

function safeJsonParse(raw, fallback) {
  try {
    return JSON.parse(raw);
  } catch (_) {
    return fallback;
  }
}

function normalizeStatus(status) {
  const raw = String(status || "");
  if (raw === "in_progress") return "in-progress";
  if (raw === "changes_requested") return "changes-requested";
  return raw;
}

function isoNow() {
  return new Date().toISOString();
}

function parseIsoMs(value) {
  if (!value || typeof value !== "string") return null;
  const ms = Date.parse(value);
  return Number.isFinite(ms) ? ms : null;
}

function loadRuntimeState() {
  try {
    if (!existsSync(EXECUTOR_RUNTIME_FILE)) {
      return { healthyWindows: 0, updatedAt: null };
    }
    const parsed = safeJsonParse(readFileSync(EXECUTOR_RUNTIME_FILE, "utf-8"), {});
    return {
      healthyWindows: Number(parsed.healthyWindows || 0) || 0,
      updatedAt: parsed.updatedAt || null,
    };
  } catch (_) {
    return { healthyWindows: 0, updatedAt: null };
  }
}

function saveRuntimeState() {
  try {
    ensureParentDir(EXECUTOR_RUNTIME_FILE);
    const payload = {
      healthyWindows: Number(runtimeState.healthyWindows || 0) || 0,
      updatedAt: isoNow(),
    };
    const tmp = `${EXECUTOR_RUNTIME_FILE}.tmp`;
    writeFileSync(tmp, JSON.stringify(payload, null, 2) + "\n");
    renameSync(tmp, EXECUTOR_RUNTIME_FILE);
  } catch (err) {
    log(`Warning: failed to persist runtime state: ${err.message}`);
  }
}

function pidAlive(pid) {
  const n = Number(pid);
  if (!Number.isInteger(n) || n <= 0) return false;
  try {
    process.kill(n, 0);
    return true;
  } catch (_) {
    return false;
  }
}

function acquireSingleInstanceLock() {
  ensureParentDir(LOCK_FILE);
  const payload = {
    pid: process.pid,
    startedAt: isoNow(),
    host: process.env.HOSTNAME || "unknown",
  };

  if (!existsSync(LOCK_FILE)) {
    writeFileSync(LOCK_FILE, JSON.stringify(payload, null, 2) + "\n");
    return;
  }

  const existing = safeJsonParse(readFileSync(LOCK_FILE, "utf-8"), {});
  const existingPid = Number(existing.pid || 0);
  if (existingPid && existingPid !== process.pid && pidAlive(existingPid)) {
    log(`Another task-executor instance is already running (pid ${existingPid}). Exiting.`);
    process.exit(1);
  }

  // Stale lock (dead pid) -> replace.
  writeFileSync(LOCK_FILE, JSON.stringify(payload, null, 2) + "\n");
}

function releaseSingleInstanceLock() {
  try {
    if (!existsSync(LOCK_FILE)) return;
    const existing = safeJsonParse(readFileSync(LOCK_FILE, "utf-8"), {});
    if (Number(existing.pid || 0) === process.pid) {
      unlinkSync(LOCK_FILE);
    }
  } catch (_) {
    // best effort
  }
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
  task.updatedAt = isoNow();
  if (!Array.isArray(data)) {
    data.master.tasks = tasks;
  }
  saveTasksAtomic(data);
}

function appendOutcome(event) {
  try {
    ensureParentDir(EXECUTOR_OUTCOME_LOG);
    const payload = {
      ts: isoNow(),
      ...event,
    };
    appendFileSync(EXECUTOR_OUTCOME_LOG, JSON.stringify(payload) + "\n", "utf-8");
  } catch (_) {
    // best effort only
  }
}

function loadHumansMap() {
  try {
    if (!existsSync(HUMANS_FILE)) {
      return {
        kas: {
          id: "kas",
          display: "Kelvin",
          notifyTargets: ["telegram:1129753305"],
        },
      };
    }
    const parsed = safeJsonParse(readFileSync(HUMANS_FILE, "utf-8"), {});
    const humans = Array.isArray(parsed.humans) ? parsed.humans : [];
    const out = {};
    for (const human of humans) {
      if (!human || typeof human !== "object") continue;
      const id = String(human.id || "").trim();
      if (!id) continue;
      out[id] = human;
    }
    if (!out.kas) {
      out.kas = {
        id: "kas",
        display: "Kelvin",
        notifyTargets: ["telegram:1129753305"],
      };
    }
    return out;
  } catch (_) {
    return {
      kas: {
        id: "kas",
        display: "Kelvin",
        notifyTargets: ["telegram:1129753305"],
      },
    };
  }
}

function parseTelegramTarget(token) {
  const raw = String(token || "").trim();
  if (!raw) return null;

  if (raw.toLowerCase().startsWith("telegram:")) {
    const rest = raw.slice("telegram:".length).trim();
    if (!rest) return null;
    const parts = rest.split(":");
    if (parts.length === 1) {
      return { account: null, target: parts[0].trim() };
    }
    const account = parts.shift()?.trim() || null;
    const target = parts.join(":").trim();
    if (!target) return null;
    return { account, target };
  }

  if (/^-?\d+$/.test(raw) || raw.startsWith("@")) {
    return { account: null, target: raw };
  }
  return null;
}

function notifyTargetToken(token, msg) {
  const parsed = parseTelegramTarget(token);
  if (!parsed) return false;
  notifyTelegram(parsed.target, msg, parsed.account);
  return true;
}

function resolveHumanNotifyTargets(humanToken) {
  const token = String(humanToken || "").trim();
  if (!token.startsWith("human:")) return [];
  const humanId = token.split(":", 2)[1]?.trim();
  if (!humanId) return [];
  const humans = loadHumansMap();
  const human = humans[humanId];
  if (!human || !Array.isArray(human.notifyTargets)) return [];
  return human.notifyTargets.map((t) => String(t || "").trim()).filter(Boolean);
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

function triggerModelHealthRefresh() {
  const now = Date.now();
  if (now - lastModelRefreshAt < MODEL_HEALTH_REFRESH_MS) return;
  lastModelRefreshAt = now;

  if (!existsSync(MODEL_HEALTH_TRACKER)) return;

  try {
    execFileSync("python3", [MODEL_HEALTH_TRACKER], {
      timeout: 15_000,
      stdio: "ignore",
      env: { ...process.env, OPENCLAW_STATE_DIR: WORKSPACE },
    });
  } catch (err) {
    log(`Warning: model health refresh failed: ${err.message}`);
  }
}

function loadModelHealthSnapshot() {
  try {
    if (!existsSync(MODEL_HEALTH_FILE)) return {};
    return safeJsonParse(readFileSync(MODEL_HEALTH_FILE, "utf-8"), {});
  } catch (_) {
    return {};
  }
}

function evaluateAllocationGate(task, agentId) {
  const health = loadModelHealthSnapshot();
  const allocation = (health && typeof health.allocationHealth === "object") ? health.allocationHealth : {};
  const decisions = (allocation && typeof allocation.decisions === "object") ? allocation.decisions : {};
  const dec = decisions[agentId] || decisions[String(agentId).toLowerCase()] || null;

  const rawDecision = String(dec?.decision || allocation.defaultDecision || allocation.decision || "allow").toLowerCase();
  const denied = ["deny", "blocked", "pause", "hold", "unhealthy"].includes(rawDecision);
  const decision = denied ? "deny" : "allow";
  const cooldownSeconds = Number(dec?.cooldownSeconds || dec?.retryAfterSec || allocation.cooldownSeconds || allocation.retryAfterSec || 120) || 120;
  const provider = String(dec?.provider || dec?.lastErrorProvider || "").trim() || null;
  const model = String(dec?.model || dec?.lastErrorModel || "").trim() || null;

  const retryAfter = new Date(Date.now() + cooldownSeconds * 1000).toISOString();
  const reason = String(dec?.reason || allocation.reason || (denied ? "allocation_gate_denied" : "allocation_gate_allow"));

  return {
    decision,
    reason,
    checkedAt: isoNow(),
    retryAfter,
    provider,
    model,
    sourceGeneratedAt: health.generatedAt || null,
  };
}

function isGlobalHealthGreen(health) {
  const allocation = (health && typeof health.allocationHealth === "object") ? health.allocationHealth : {};
  const rawDecision = String(allocation.defaultDecision || allocation.decision || "allow").toLowerCase();
  if (["deny", "blocked", "pause", "hold", "unhealthy"].includes(rawDecision)) return false;

  if (allocation.healthy === false) return false;

  const unhealthyProviders = Array.isArray(allocation.unhealthyProviders) ? allocation.unhealthyProviders : [];
  const healthyProviders = Array.isArray(allocation.healthyProviders) ? allocation.healthyProviders : [];
  if (unhealthyProviders.length > 0 && healthyProviders.length === 0) return false;

  const modelHealth = (health && typeof health.modelHealth === "object") ? health.modelHealth : {};
  const severity = String(modelHealth.severity || modelHealth.status || "").toLowerCase();
  if (["critical", "error", "down", "red"].includes(severity)) return false;

  return true;
}

function updateHealthWindowState() {
  const health = loadModelHealthSnapshot();
  const green = isGlobalHealthGreen(health);
  runtimeState.healthyWindows = green ? (Number(runtimeState.healthyWindows || 0) + 1) : 0;
  runtimeState.updatedAt = isoNow();
  saveRuntimeState();
}

function detectProviderModel(stderr, task) {
  const out = { provider: null, model: null };
  const gate = task?.metadata?.allocationGate || {};
  const last = task?.metadata?.lastAllocation || {};

  const fromMetaProvider = String(gate.provider || last.provider || task?.metadata?.lastErrorProvider || "").trim();
  const fromMetaModel = String(gate.model || last.model || task?.metadata?.lastErrorModel || "").trim();

  if (fromMetaProvider) out.provider = fromMetaProvider;
  if (fromMetaModel) out.model = fromMetaModel;

  const raw = String(stderr || "");
  const modelRefMatch = raw.match(/([a-z0-9-]+)\/([a-zA-Z0-9._:-]+)/i);
  if (modelRefMatch) {
    out.provider = out.provider || modelRefMatch[1].toLowerCase();
    out.model = out.model || modelRefMatch[2];
  }

  const providerMatch = raw.match(/\b(openai|anthropic|google|openrouter|xai|deepseek|mistral|groq|claude-cli|openai-codex)\b/i);
  if (providerMatch) {
    out.provider = out.provider || providerMatch[1].toLowerCase();
  }

  return out;
}

function maybeHandleHumanReview(task, reviewerId) {
  if (!String(reviewerId || "").startsWith("human:")) return false;

  const humanId = String(reviewerId).split(":", 2)[1] || "";
  const nowMs = Date.now();

  const currentMeta = task.metadata && typeof task.metadata === "object" ? task.metadata : {};
  const reviewMeta = currentMeta.humanReview && typeof currentMeta.humanReview === "object"
    ? currentMeta.humanReview
    : {};

  const notifiedAtMs = parseIsoMs(reviewMeta.notifiedAt || null);
  const lastReminderAtMs = parseIsoMs(reviewMeta.lastReminderAt || null);

  let shouldNotify = false;
  let reminder = false;

  if (!notifiedAtMs) {
    shouldNotify = true;
  } else {
    const anchor = lastReminderAtMs || notifiedAtMs;
    if (anchor && nowMs - anchor >= HUMAN_REVIEW_REMINDER_MS) {
      shouldNotify = true;
      reminder = true;
    }
  }

  if (shouldNotify) {
    const ageMin = (() => {
      const refMs = parseIsoMs(currentMeta.lastDispatchedAt || currentMeta.createdAt || task.updatedAt || null);
      if (!refMs) return null;
      return Math.max(0, Math.round((nowMs - refMs) / 60000));
    })();
    const head = reminder ? "⏰ Human review reminder" : "🔎 Human review requested";
    const agePart = ageMin == null ? "" : `\nAge: ${ageMin}m`;
    const msg = `${head}\nT${task.id}: ${task.title || "(untitled)"}${agePart}\nReviewer: human:${humanId}`;

    // Route human-review notifications to Status Updates group (not Kas DM).
    notifyStatus(msg);

    updateTaskInPlace(task.id, (t) => {
      if (!t.metadata || typeof t.metadata !== "object") t.metadata = {};
      const hr = t.metadata.humanReview && typeof t.metadata.humanReview === "object"
        ? t.metadata.humanReview
        : {};
      hr.reviewerId = humanId;
      hr.notifyCount = Number(hr.notifyCount || 0) + 1;
      if (!hr.notifiedAt) hr.notifiedAt = isoNow();
      if (reminder) hr.lastReminderAt = isoNow();
      t.metadata.humanReview = hr;
      t.metadata.allocationGate = {
        decision: "allow",
        reason: "human_review_queue",
        checkedAt: isoNow(),
      };
    });
  } else if (!reviewMeta.reviewerId) {
    updateTaskInPlace(task.id, (t) => {
      if (!t.metadata || typeof t.metadata !== "object") t.metadata = {};
      const hr = t.metadata.humanReview && typeof t.metadata.humanReview === "object"
        ? t.metadata.humanReview
        : {};
      hr.reviewerId = humanId;
      t.metadata.humanReview = hr;
    });
  }

  return true;
}

function reconcileOrphans(tasks) {
  const nowMs = Date.now();
  for (const task of tasks) {
    if (!task || typeof task !== "object") continue;
    if (normalizeStatus(task.status) !== "in-progress") continue;
    if (activeRuns.has(task.id)) continue;

    const lastDispatchedAt = parseIsoMs(task?.metadata?.lastDispatchedAt || null);
    if (!lastDispatchedAt) continue;
    if (nowMs - lastDispatchedAt <= ORPHAN_STALE_MS) continue;

    const runPhase = String(task?.metadata?.runPhase || "work");
    const revertStatus = runPhase === "review" ? "review" : "pending";

    log(`Orphan reconciliation: T${task.id} in-progress with no active child for >20m -> ${revertStatus}`);
    appendIncident({
      severity: "warning",
      category: "data-inconsistency",
      summary: `Orphaned in-progress task reconciled: T${task.id}`,
      source: "task-executor",
      context: {
        task_id: task.id,
        run_phase: runPhase,
        from: "in-progress",
        to: revertStatus,
      },
    });

    updateTaskInPlace(task.id, (t) => {
      t.status = revertStatus;
      if (!t.metadata || typeof t.metadata !== "object") t.metadata = {};
      t.metadata.orphanReconciledAt = isoNow();
      t.metadata.orphanReason = "in-progress with no active child > 20m";
      t.metadata.lastErrorType = "orphaned_in_progress";
      t.metadata.retryAfter = null;
    });
  }
}

function autoRecoverRateLimitedBlockedTasks(tasks) {
  if ((Number(runtimeState.healthyWindows || 0) || 0) < 2) return;

  for (const task of tasks) {
    if (!task || typeof task !== "object") continue;
    const st = normalizeStatus(task.status);
    if (st !== "blocked") continue;
    const errType = String(task?.metadata?.lastErrorType || "").toLowerCase();
    if (errType !== "rate_limit") continue;
    if (activeRuns.has(task.id)) continue;

    const runPhase = String(task?.metadata?.runPhase || "work");
    const targetStatus = runPhase === "review" ? "review" : "pending";

    log(`Rate-limit auto-recovery: T${task.id} blocked -> ${targetStatus} (healthy windows=${runtimeState.healthyWindows})`);

    appendIncident({
      severity: "info",
      category: "rate-limit",
      summary: `Auto-recovered rate-limited task T${task.id}`,
      source: "task-executor",
      context: {
        task_id: task.id,
        from: "blocked",
        to: targetStatus,
        healthy_windows: runtimeState.healthyWindows,
      },
    });

    updateTaskInPlace(task.id, (t) => {
      t.status = targetStatus;
      if (!t.metadata || typeof t.metadata !== "object") t.metadata = {};
      t.metadata.rateLimitRecoveredAt = isoNow();
      t.metadata.blockerReason = null;
      t.metadata.retryAfter = null;
      t.metadata.allocationGate = {
        decision: "allow",
        reason: "rate_limit_recovered_after_green_windows",
        checkedAt: isoNow(),
      };
    });
  }
}

function dispatchAgent(task, runPhase, gateDecision) {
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

  const sessionId = randomUUID();

  log(`Dispatching T${task.id} -> ${agentId} (phase: ${runPhase}, session: ${sessionId.slice(0, 8)})`);

  updateTaskInPlace(task.id, (t) => {
    t.status = "in-progress";
    if (!t.metadata || typeof t.metadata !== "object") t.metadata = {};
    t.metadata.runPhase = runPhase;
    t.metadata.lastDispatchedAt = isoNow();
    t.metadata.dispatchedBy = "task-executor";
    t.metadata.sessionId = sessionId;
    t.metadata.retryAfter = null;
    t.metadata.lastErrorType = null;
    if (gateDecision) {
      t.metadata.allocationGate = {
        decision: gateDecision.decision,
        reason: gateDecision.reason,
        checkedAt: gateDecision.checkedAt,
      };
      if (gateDecision.provider || gateDecision.model) {
        t.metadata.lastAllocation = {
          provider: gateDecision.provider || null,
          model: gateDecision.model || null,
          at: gateDecision.checkedAt,
        };
      }
    }
    if (runPhase === "review" && resolvedReviewer) {
      t.metadata.reviewRouting = {
        applied: resolvedReviewer.applied,
        sourceReviewer: resolvedReviewer.source,
        routedTo: resolvedReviewer.reviewer,
        reason: resolvedReviewer.reason,
      };
    }
  });

  const shortTitle = (task.title || "").slice(0, 60);
  const phaseLabel = runPhase === "review" ? "🔍 Review" : "⚙️ Start";
  notifyStatus(`${phaseLabel} T${task.id} -> ${agentId}\n${shortTitle}`);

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

  const { tasks } = loadTasks();
  const task = tasks.find((t) => t.id === taskId);
  if (!task) {
    log(`Task ${taskId} vanished after child exit`);
    return;
  }

  const currentStatus = normalizeStatus(task.status);
  const acceptedStatuses = new Set(["review", "blocked", "done", "pending", "changes-requested"]);

  if (currentStatus !== "in-progress" && acceptedStatuses.has(currentStatus)) {
    log(`T${taskId} agent set status to '${currentStatus}' — leaving it`);

    updateTaskInPlace(taskId, (t) => {
      if (!t.metadata || typeof t.metadata !== "object") t.metadata = {};
      t.metadata.retryAfter = null;
      if (runPhase === "review" && (currentStatus === "pending" || currentStatus === "changes-requested")) {
        t.metadata.reviewCompletedAt = isoNow();
      }
      if (currentStatus === "done") {
        t.metadata.retryCount = 0;
      }
    });

    const statusEmoji = {
      done: "✅",
      review: "🔍",
      blocked: "🚫",
      pending: "⏳",
      "changes-requested": "📝",
    };
    const emoji = statusEmoji[currentStatus] || "📌";
    const exitTitle = (task.title || "").slice(0, 60);
    notifyStatus(`${emoji} T${taskId}: ${currentStatus}\n${exitTitle}`);

    const inferred = detectProviderModel(stderr, task);
    appendOutcome({
      taskId,
      phase: runPhase,
      agentId: runPhase === "review" ? resolveReviewerForReview(task).reviewer : (task.assignee || "coder"),
      outcome: "success",
      status: currentStatus,
      provider: inferred.provider,
      model: inferred.model,
      exitCode,
      signal,
    });
    return;
  }

  const isRateLimit = /rate.?limit|429|too many requests|cooldown|throttl/i.test(stderr);
  const isContextOverflow = /context.?(length|window|overflow|limit)|max.?tokens/i.test(stderr);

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

  const inferred = detectProviderModel(stderr, task);
  const oldRetryCount = Number(task.metadata?.retryCount || 0) || 0;
  const retryCount = isRateLimit ? oldRetryCount : oldRetryCount + 1;

  if (!isRateLimit && retryCount > MAX_RETRIES) {
    log(`T${taskId} exceeded max retries (${MAX_RETRIES}) — marking blocked`);
    appendIncident({
      severity: "error",
      category: "retry-exhausted",
      summary: `T${taskId} exceeded ${MAX_RETRIES} retries — blocked`,
      source: "task-executor",
      parent_id: crashIncId,
      context: { task_id: taskId, phase: runPhase, retry_count: retryCount, exit_code: exitCode },
    });

    updateTaskInPlace(taskId, (t) => {
      t.status = "blocked";
      if (!t.metadata || typeof t.metadata !== "object") t.metadata = {};
      t.metadata.retryCount = retryCount;
      t.metadata.blockerReason = `Max retries exceeded (${MAX_RETRIES}). Last exit: code=${exitCode}`;
      t.metadata.lastErrorType = isContextOverflow ? "context_overflow" : "agent_crash";
      t.metadata.lastErrorProvider = inferred.provider;
      t.metadata.lastErrorModel = inferred.model;
      t.metadata.allocationGate = {
        decision: "deny",
        reason: "retry_exhausted",
        checkedAt: isoNow(),
      };
    });

    const blockedTitle = (task.title || "").slice(0, 60);
    notifyStatus(`🚫 T${taskId} BLOCKED (${MAX_RETRIES} retries exhausted)\n${blockedTitle}`);

    appendOutcome({
      taskId,
      phase: runPhase,
      agentId: runPhase === "review" ? resolveReviewerForReview(task).reviewer : (task.assignee || "coder"),
      outcome: "failure",
      status: "blocked",
      provider: inferred.provider,
      model: inferred.model,
      errorType: "retry_exhausted",
      exitCode,
      signal,
    });
    return;
  }

  const revertStatus = runPhase === "review" ? "review" : "pending";
  const retryAfter = computeRetryAfter(retryCount || 1, isRateLimit);
  const delaySec = Math.round((new Date(retryAfter).getTime() - Date.now()) / 1000);
  log(`T${taskId} reverting to '${revertStatus}' (retry ${retryCount}/${MAX_RETRIES}, backoff ${delaySec}s${isRateLimit ? " [rate-limit circuit]" : ""})`);

  updateTaskInPlace(taskId, (t) => {
    t.status = revertStatus;
    if (!t.metadata || typeof t.metadata !== "object") t.metadata = {};
    t.metadata.retryCount = retryCount;
    t.metadata.lastRevertAt = isoNow();
    t.metadata.lastExitCode = exitCode;
    t.metadata.retryAfter = retryAfter;
    t.metadata.lastErrorProvider = inferred.provider;
    t.metadata.lastErrorModel = inferred.model;

    if (isRateLimit) {
      t.metadata.lastErrorType = "rate_limit";
      t.metadata.allocationGate = {
        decision: "deny",
        reason: "rate_limit_circuit_open",
        checkedAt: isoNow(),
      };
    } else if (isContextOverflow) {
      t.metadata.lastErrorType = "context_overflow";
    } else {
      t.metadata.lastErrorType = "agent_crash";
    }
  });

  appendOutcome({
    taskId,
    phase: runPhase,
    agentId: runPhase === "review" ? resolveReviewerForReview(task).reviewer : (task.assignee || "coder"),
    outcome: "failure",
    status: revertStatus,
    provider: inferred.provider,
    model: inferred.model,
    errorType: isRateLimit ? "rate_limit" : (isContextOverflow ? "context_overflow" : "agent_crash"),
    exitCode,
    signal,
  });
}

// --- Main Loop ---
function tick() {
  triggerModelHealthRefresh();
  updateHealthWindowState();

  // Reap hung children.
  const now = Date.now();
  for (const [taskId, run] of activeRuns) {
    const elapsed = now - run.startedAt;
    if (elapsed > MAX_CHILD_RUNTIME_MS) {
      log(`T${taskId} exceeded max runtime (${Math.round(elapsed / 60000)}m) — killing pid ${run.proc.pid}`);
      run.proc.kill("SIGKILL");
      notifyOps(`⏰ T${taskId} killed (>${Math.round(MAX_CHILD_RUNTIME_MS / 60000)}m timeout)\nAgent: ${run.agentId}`);
    }
  }

  const initial = loadTasks();
  reconcileOrphans(initial.tasks);
  autoRecoverRateLimitedBlockedTasks(initial.tasks);

  if (activeRuns.size >= MAX_CONCURRENT) return;

  const { tasks } = loadTasks();
  const nowISO = isoNow();

  // 1. Dispatch work queue (pending + changes-requested).
  const pendingWork = tasks.filter((t) => {
    const st = normalizeStatus(t.status);
    return (
      (st === "pending" || st === "changes-requested") &&
      t.assignee &&
      (t.priority || "medium") !== "backlog" &&
      !activeRuns.has(t.id) &&
      (!t.metadata?.retryAfter || t.metadata.retryAfter <= nowISO)
    );
  });

  const priorityOrder = { critical: 0, high: 1, medium: 2, low: 3, backlog: 4 };
  pendingWork.sort((a, b) => (priorityOrder[a.priority] ?? 2) - (priorityOrder[b.priority] ?? 2));

  for (const task of pendingWork) {
    if (activeRuns.size >= MAX_CONCURRENT) break;
    const agentId = task.assignee;
    if (countActiveByAgent(agentId) >= MAX_PER_AGENT) continue;

    const gate = evaluateAllocationGate(task, agentId);
    if (gate.decision === "deny") {
      updateTaskInPlace(task.id, (t) => {
        if (!t.metadata || typeof t.metadata !== "object") t.metadata = {};
        t.metadata.allocationGate = {
          decision: gate.decision,
          reason: gate.reason,
          checkedAt: gate.checkedAt,
        };
        t.metadata.retryAfter = gate.retryAfter;
      });
      continue;
    }

    dispatchAgent(task, "work", gate);
  }

  // 2. Dispatch review queue.
  const pendingReview = tasks.filter((t) => {
    const st = normalizeStatus(t.status);
    return (
      st === "review" &&
      !activeRuns.has(t.id) &&
      (!t.metadata?.retryAfter || t.metadata.retryAfter <= nowISO)
    );
  });

  for (const task of pendingReview) {
    if (activeRuns.size >= MAX_CONCURRENT) break;

    const reviewer = resolveReviewerForReview(task).reviewer;
    if (maybeHandleHumanReview(task, reviewer)) {
      continue;
    }

    if (countActiveByAgent(reviewer) >= MAX_PER_AGENT) continue;

    const gate = evaluateAllocationGate(task, reviewer);
    if (gate.decision === "deny") {
      updateTaskInPlace(task.id, (t) => {
        if (!t.metadata || typeof t.metadata !== "object") t.metadata = {};
        t.metadata.allocationGate = {
          decision: gate.decision,
          reason: gate.reason,
          checkedAt: gate.checkedAt,
        };
        t.metadata.retryAfter = gate.retryAfter;
      });
      continue;
    }

    dispatchAgent(task, "review", gate);
  }
}

// --- Graceful Shutdown ---
function shutdown(sig) {
  log(`Received ${sig}, shutting down...`);
  for (const [taskId, run] of activeRuns) {
    log(`Killing child for T${taskId} (pid ${run.proc.pid})`);
    run.proc.kill("SIGTERM");
  }

  setTimeout(() => {
    for (const [taskId, run] of activeRuns) {
      log(`Force-killing child for T${taskId}`);
      run.proc.kill("SIGKILL");
    }
    releaseSingleInstanceLock();
    process.exit(0);
  }, 5000);
}

process.on("SIGTERM", () => shutdown("SIGTERM"));
process.on("SIGINT", () => shutdown("SIGINT"));
process.on("exit", () => {
  releaseSingleInstanceLock();
});

// --- Start ---
acquireSingleInstanceLock();
log("Task executor daemon starting");
log(`Workspace: ${WORKSPACE}`);
log(`Tasks file: ${TASKS_FILE}`);
log(`Max concurrent: ${MAX_CONCURRENT}, Max per agent: ${MAX_PER_AGENT}`);
log(`Poll interval: ${POLL_INTERVAL_MS}ms`);

triggerModelHealthRefresh();
updateHealthWindowState();

tick();
setInterval(tick, POLL_INTERVAL_MS);
