#!/usr/bin/env node
/**
 * OpenClaw MCP Server
 *
 * Single tool: `delegate`. Creates a tracked task in tasks.json.
 * The task executor daemon handles dispatch.
 *
 * Protocol: MCP over stdio (JSON-RPC 2.0, one JSON object per line)
 */

import { readFileSync, existsSync } from "node:fs";
import { createInterface } from "node:readline";
import * as http from "node:http";
import { appendIncident } from "./incident.mjs";

// --- Config ---
const WORKSPACE = process.env.OPENCLAW_STATE_DIR || `${process.env.HOME}/.openclaw/workspace`;
const TASKCORE_PORT = parseInt(process.env.ORCHESTRATOR_PORT || "18800", 10);
const TASKCORE_BASE = `http://127.0.0.1:${TASKCORE_PORT}`;
const REGISTRY_FILE = `${WORKSPACE}/agents/registry.json`;

// --- Agent Registry (single source of truth) ---
function loadRegistry() {
  try {
    if (existsSync(REGISTRY_FILE)) {
      return JSON.parse(readFileSync(REGISTRY_FILE, "utf-8"));
    }
  } catch (_) {}
  return { agents: [], members: [], specialRoles: { reviewer: [], consulted: [] } };
}

function registryChoices(field) {
  const reg = loadRegistry();
  const agents = (reg.agents || []).filter(a => a[field]).map(a => a.id);
  const members = (reg.members || []).filter(m => m[field]).map(m => m.id);
  const extras = (reg.specialRoles || {})[field] || [];
  return [...agents, ...members, ...extras];
}

function buildAssigneeDescription() {
  const reg = loadRegistry();
  const agentParts = (reg.agents || [])
    .filter(a => a.assignable)
    .map(a => `"${a.id}" for ${a.role.toLowerCase()}`);
  const memberParts = (reg.members || [])
    .filter(m => m.assignable)
    .map(m => `"${m.id}" (${m.name || m.id})`);
  const humanNote = memberParts.length > 0
    ? ` Human members: ${memberParts.join(", ")} (tasks assigned to humans are not auto-dispatched).`
    : "";
  return `Agent to assign: ${agentParts.join(", ")}.${humanNote} When set, the executor daemon dispatches automatically.`;
}

const EXPLICIT_EMPTY_INFORMED_MARKERS = new Set(["none", "off", "false", "0", "-", "null"]);
const SESSION_INFORMED_MARKERS = new Set(["session", "current-session", "telegram:session"]);

function parseTelegramInformedFromSessionKey(sessionKey) {
  if (!sessionKey || typeof sessionKey !== "string") return null;
  const parts = sessionKey.trim().split(":");
  const telegramIdx = parts.findIndex((p) => p.toLowerCase() === "telegram");
  if (telegramIdx < 0) return null;

  const scope = (parts[telegramIdx + 1] || "").toLowerCase();
  if (scope === "direct" || scope === "group") {
    const target = parts.slice(telegramIdx + 2).join(":").trim();
    return target ? `telegram:${target}` : null;
  }

  const accountId = parts[telegramIdx + 1] || "";
  const nestedScope = (parts[telegramIdx + 2] || "").toLowerCase();
  if (accountId && (nestedScope === "direct" || nestedScope === "group")) {
    const target = parts.slice(telegramIdx + 3).join(":").trim();
    if (target) {
      return `telegram:${accountId}:${target}`;
    }
  }
  return null;
}

function splitInformedValues(raw) {
  const out = [];
  const pushValue = (value) => {
    if (typeof value !== "string") return;
    for (const chunk of value.split(",")) {
      const trimmed = chunk.trim();
      if (trimmed) out.push(trimmed);
    }
  };

  if (Array.isArray(raw)) {
    for (const entry of raw) {
      pushValue(entry);
    }
  } else {
    pushValue(raw);
  }
  return out;
}

function normalizeInformed(raw, { allowEnvDefault = true } = {}) {
  const tokens = splitInformedValues(raw);
  if (tokens.length === 0) {
    if (!allowEnvDefault) return [];
    const rawEnv = process.env.OPENCLAW_DELEGATE_INFORMED || process.env.OPENCLAW_INFORMED || "";
    return normalizeInformed(rawEnv, { allowEnvDefault: false });
  }

  let explicitEmpty = false;
  const out = [];
  const sessionKey = process.env.OPENCLAW_SESSION_KEY || process.env.SESSION_KEY || "";

  for (const token of tokens) {
    const lowered = token.toLowerCase();
    if (EXPLICIT_EMPTY_INFORMED_MARKERS.has(lowered)) {
      explicitEmpty = true;
      continue;
    }
    if (SESSION_INFORMED_MARKERS.has(lowered)) {
      const inferred = parseTelegramInformedFromSessionKey(sessionKey);
      if (inferred) out.push(inferred);
      continue;
    }
    out.push(token);
  }

  if (explicitEmpty) {
    return [];
  }
  return [...new Set(out)];
}

// --- MCP Tool Definition ---
const TOOLS = [
  {
    name: "delegate",
    description:
      "Create a tracked task and optionally assign it for automatic dispatch. The task executor daemon picks up assigned tasks and spawns the appropriate agent. Use this for all delegation — it replaces taskmaster_spawn, taskmaster_create, and sessions_spawn.",
    inputSchema: {
      type: "object",
      properties: {
        title: {
          type: "string",
          description: "Short title for the task (shown on dashboard and in agent prompts).",
        },
        task: {
          type: "string",
          description:
            "Detailed task description for the agent. Include: objective, relevant file paths, expected output, success criteria, and scope boundaries.",
        },
        assignee: {
          type: "string",
          description: buildAssigneeDescription(),
          enum: registryChoices("assignable"),
        },
        priority: {
          type: "string",
          description:
            'Task priority. "backlog" tasks are tracked but not auto-dispatched. Default: "medium".',
          enum: ["backlog", "low", "medium", "high", "critical"],
        },
        reviewer: {
          type: "string",
          description:
            "Agent or role that reviews the completed work. When the assignee marks review, the executor dispatches the reviewer automatically.",
          enum: registryChoices("reviewer"),
        },
        consulted: {
          type: "string",
          description:
            "Agent to ask if the assignee gets blocked. Shown in the agent's task prompt.",
          enum: registryChoices("consulted"),
        },
        informed: {
          type: "array",
          items: { type: "string" },
          description:
            "Optional notification targets to inform on review/blocked/done transitions. Omit for fire-and-forget. Format: telegram:<chatId>, telegram:<accountId>:<chatId>, or session. Use none/off to disable.",
        },
        dependsOn: {
          type: "array",
          items: { type: "string" },
          description:
            "Optional task IDs that this task depends on. The new task will start in 'waiting' condition until all dependencies complete.",
        },
      },
      required: ["title", "task"],
    },
  },
  {
    name: "list_available_tasks",
    description:
      "List tasks available for you to claim and work on. Returns dispatchable tasks (ready, not leased, not terminal) sorted by priority. Use this to decide what to work on next.",
    inputSchema: {
      type: "object",
      properties: {
        agent_id: {
          type: "string",
          description: "Your agent ID. If provided, results are filtered to tasks assigned to you or unassigned.",
        },
        include_unassigned: {
          type: "boolean",
          description: "Include tasks with no assignee (default: true).",
        },
        limit: {
          type: "number",
          description: "Max number of tasks to return (default: 10).",
        },
      },
    },
  },
  {
    name: "claim_task",
    description:
      "Claim a task for execution. This atomically leases the task to you — no other agent can work on it while you hold the lease. After claiming, start a fresh context (/new) for clean task isolation, unless the task is closely related to your current work. The response includes the full task details (description, failure history, review feedback) so you have everything you need.",
    inputSchema: {
      type: "object",
      properties: {
        task_id: {
          type: "string",
          description: "The task ID to claim (e.g. '123').",
        },
        agent_id: {
          type: "string",
          description: "Your agent ID (e.g. 'coder', 'analyst', 'overseer').",
        },
        session_key: {
          type: "string",
          description: "Your current session key (for session log tracking). Optional.",
        },
      },
      required: ["task_id", "agent_id"],
    },
  },
  {
    name: "complete_task",
    description:
      "Mark a task as completed. Provide evidence of what was accomplished so the reviewer (if any) can verify your work.",
    inputSchema: {
      type: "object",
      properties: {
        task_id: {
          type: "string",
          description: "The task ID to complete.",
        },
        evidence: {
          type: "string",
          description: "Summary of what was accomplished, files changed, how to verify.",
        },
        cost: {
          type: "number",
          description: "Optional cost to report before completing (e.g. API tokens consumed).",
        },
      },
      required: ["task_id", "evidence"],
    },
  },
  {
    name: "submit_for_review",
    description:
      "Submit your work on a task for review. Use this when the task has a reviewer assigned and you believe your work is ready for inspection.",
    inputSchema: {
      type: "object",
      properties: {
        task_id: {
          type: "string",
          description: "The task ID to submit for review.",
        },
        evidence: {
          type: "string",
          description: "Summary of changes and how the reviewer should verify them.",
        },
      },
      required: ["task_id", "evidence"],
    },
  },
  {
    name: "block_task",
    description:
      "Mark a task as blocked when you cannot proceed. Explain what is blocking progress so it can be resolved.",
    inputSchema: {
      type: "object",
      properties: {
        task_id: {
          type: "string",
          description: "The task ID to block.",
        },
        blocker: {
          type: "string",
          description: "What is preventing progress (missing info, dependency, access issue, etc.).",
        },
        cost: {
          type: "number",
          description: "Optional cost to report before blocking (e.g. API tokens consumed).",
        },
      },
      required: ["task_id", "blocker"],
    },
  },
  {
    name: "release_task",
    description:
      "Release a claimed task back to the queue without completing it. Use this when you realize you cannot handle the task right now (wrong expertise, need to context-switch, etc.). The task becomes available for another agent or a future attempt.",
    inputSchema: {
      type: "object",
      properties: {
        task_id: {
          type: "string",
          description: "The task ID to release.",
        },
        reason: {
          type: "string",
          description: "Why you are releasing the task.",
        },
        work_performed: {
          type: "boolean",
          description: "Whether meaningful work was done before releasing. If true, counts as an attempt. Default: false.",
        },
        cost: {
          type: "number",
          description: "Optional cost to report before releasing (e.g. API tokens consumed).",
        },
      },
      required: ["task_id"],
    },
  },
  {
    name: "extend_lease",
    description:
      "Extend your lease on a task. Call this periodically while actively working to prevent lease expiry. Default extension is 15 minutes.",
    inputSchema: {
      type: "object",
      properties: {
        task_id: {
          type: "string",
          description: "The task ID to extend the lease for.",
        },
        duration_ms: {
          type: "number",
          description: "Lease extension duration in milliseconds. Default: 900000 (15 minutes).",
        },
      },
      required: ["task_id"],
    },
  },
  {
    name: "report_cost",
    description:
      "Report cost consumed while working on a task (e.g. API tokens, compute). Can be called multiple times — costs are accumulated.",
    inputSchema: {
      type: "object",
      properties: {
        task_id: {
          type: "string",
          description: "The task ID to report cost for.",
        },
        amount: {
          type: "number",
          description: "Cost amount to report (non-negative number).",
        },
      },
      required: ["task_id", "amount"],
    },
  },
  {
    name: "report_incident",
    description:
      "Report an incident — any error, unexpected behavior, timeout, or deviation from expected results. Over-reporting is preferred to under-reporting. When in doubt, report as severity=info.",
    inputSchema: {
      type: "object",
      properties: {
        severity: {
          type: "string",
          description: "Incident severity level.",
          enum: ["critical", "error", "warning", "info"],
        },
        category: {
          type: "string",
          description: "Incident category.",
          enum: [
            "agent-crash", "agent-timeout", "agent-error", "tool-failure",
            "task-blocked", "retry-exhausted", "rate-limit", "context-overflow",
            "deploy-failure", "health-check-fail", "connectivity", "pairing-failure",
            "data-inconsistency", "performance", "security", "config-error",
            "resource-exhaustion", "delivery-failure", "unexpected-behavior",
          ],
        },
        summary: {
          type: "string",
          description: "Short human-readable description of what happened.",
        },
        detail: {
          type: "string",
          description: "Extended description, error messages, stack traces (up to 4KB).",
        },
        tags: {
          type: "array",
          items: { type: "string" },
          description: "Optional tags for filtering.",
        },
        parent_incident_id: {
          type: "string",
          description: "ID of a parent incident if this is a cascading failure.",
        },
      },
      required: ["severity", "category", "summary"],
    },
  },
];

// --- Taskcore HTTP client ---
function taskcoreRequest(method, path, body) {
  return new Promise((resolve, reject) => {
    const url = new URL(path, TASKCORE_BASE);
    const data = body ? JSON.stringify(body) : undefined;

    const req = http.request(
      {
        hostname: url.hostname,
        port: url.port,
        path: url.pathname + url.search,
        method,
        headers: data
          ? { "Content-Type": "application/json", "Content-Length": Buffer.byteLength(data) }
          : {},
      },
      (res) => {
        const chunks = [];
        res.on("data", (c) => chunks.push(c));
        res.on("end", () => {
          const raw = Buffer.concat(chunks).toString("utf-8");
          try {
            resolve({ status: res.statusCode ?? 500, body: JSON.parse(raw) });
          } catch {
            resolve({ status: res.statusCode ?? 500, body: raw });
          }
        });
      },
    );
    req.on("error", reject);
    if (data) req.write(data);
    req.end();
  });
}

// --- Tool Execution ---
async function executeDelegateTool(args) {
  const body = {
    title: args.title,
    description: args.task || "",
    assignee: args.assignee || null,
    reviewer: args.reviewer || null,
    consulted: args.consulted || null,
    priority: args.priority || "medium",
    informed: normalizeInformed(args.informed),
  };

  // Forward dependsOn if provided
  if (args.dependsOn) {
    body.dependsOn = Array.isArray(args.dependsOn) ? args.dependsOn : [args.dependsOn];
  }

  const res = await taskcoreRequest("POST", "/tasks", body);

  if (res.status >= 400) {
    const errMsg = res.body?.message || res.body?.error || JSON.stringify(res.body);
    throw new Error(`Taskcore API error (${res.status}): ${errMsg}`);
  }

  const result = res.body;
  return {
    taskId: result.taskId,
    status: "created",
    assignee: result.assignee,
    priority: result.priority,
    dependsOn: result.dependsOn || undefined,
    condition: result.condition || "ready",
    message: result.message,
  };
}

// --- list_available_tasks ---
const PRIORITY_RANK = { critical: 0, high: 1, medium: 2, low: 3, backlog: 4 };

async function executeListAvailableTasks(args) {
  const res = await taskcoreRequest("GET", "/dispatchable");
  if (res.status >= 400) {
    throw new Error(`Taskcore API error (${res.status}): ${JSON.stringify(res.body)}`);
  }

  let tasks = res.body.tasks || [];
  const agentId = args.agent_id;
  const includeUnassigned = args.include_unassigned !== false;

  if (agentId) {
    tasks = tasks.filter(t => {
      if (t.assignee === agentId) return true;
      if (includeUnassigned && !t.assignee) return true;
      return false;
    });
  }

  // Sort by priority (critical first), then by creation date
  tasks.sort((a, b) => {
    const pa = PRIORITY_RANK[a.priority] ?? 2;
    const pb = PRIORITY_RANK[b.priority] ?? 2;
    if (pa !== pb) return pa - pb;
    return (a.createdAt || 0) - (b.createdAt || 0);
  });

  const limit = args.limit || 10;
  tasks = tasks.slice(0, limit);

  if (tasks.length === 0) {
    return { available: 0, message: "No tasks available for you right now.", tasks: [] };
  }

  return {
    available: tasks.length,
    tasks: tasks.map(t => ({
      id: t.id,
      title: t.title,
      phase: t.phase,
      priority: t.priority,
      assignee: t.assignee,
    })),
  };
}

// --- claim_task ---
async function executeClaimTask(args) {
  if (!args.task_id) throw new Error('"task_id" is required.');
  if (!args.agent_id) throw new Error('"agent_id" is required.');

  const res = await taskcoreRequest("POST", `/tasks/${args.task_id}/claim`, {
    agentId: args.agent_id,
    sessionKey: args.session_key || null,
  });

  if (res.status >= 400) {
    const errMsg = res.body?.message || res.body?.error || JSON.stringify(res.body);
    throw new Error(`Failed to claim task ${args.task_id}: ${errMsg}`);
  }

  return res.body;
}

// --- complete_task ---
async function executeCompleteTask(args) {
  if (!args.task_id) throw new Error('"task_id" is required.');
  if (!args.evidence) throw new Error('"evidence" is required.');

  // Report cost before completing if provided
  if (args.cost != null && args.cost > 0) {
    await taskcoreRequest("POST", `/tasks/${args.task_id}/cost`, { amount: args.cost });
  }

  const res = await taskcoreRequest("POST", `/tasks/${args.task_id}/status`, {
    status: "done",
    evidence: args.evidence,
  });

  if (res.status >= 400) {
    const errMsg = res.body?.message || res.body?.error || JSON.stringify(res.body);
    throw new Error(`Failed to complete task ${args.task_id}: ${errMsg}`);
  }

  return { completed: true, taskId: args.task_id, ...res.body };
}

// --- submit_for_review ---
async function executeSubmitForReview(args) {
  if (!args.task_id) throw new Error('"task_id" is required.');
  if (!args.evidence) throw new Error('"evidence" is required.');

  const res = await taskcoreRequest("POST", `/tasks/${args.task_id}/status`, {
    status: "review",
    evidence: args.evidence,
  });

  if (res.status >= 400) {
    const errMsg = res.body?.message || res.body?.error || JSON.stringify(res.body);
    throw new Error(`Failed to submit task ${args.task_id} for review: ${errMsg}`);
  }

  return { submitted: true, taskId: args.task_id, ...res.body };
}

// --- block_task ---
async function executeBlockTask(args) {
  if (!args.task_id) throw new Error('"task_id" is required.');
  if (!args.blocker) throw new Error('"blocker" is required.');

  // Report cost before blocking if provided
  if (args.cost != null && args.cost > 0) {
    await taskcoreRequest("POST", `/tasks/${args.task_id}/cost`, { amount: args.cost });
  }

  const res = await taskcoreRequest("POST", `/tasks/${args.task_id}/status`, {
    status: "blocked",
    blocker: args.blocker,
  });

  if (res.status >= 400) {
    const errMsg = res.body?.message || res.body?.error || JSON.stringify(res.body);
    throw new Error(`Failed to block task ${args.task_id}: ${errMsg}`);
  }

  return { blocked: true, taskId: args.task_id, ...res.body };
}

// --- release_task ---
async function executeReleaseTask(args) {
  if (!args.task_id) throw new Error('"task_id" is required.');

  const res = await taskcoreRequest("POST", `/tasks/${args.task_id}/release`, {
    reason: args.reason || "agent released task",
    workPerformed: args.work_performed ?? false,
    cost: args.cost,
  });

  if (res.status >= 400) {
    const errMsg = res.body?.message || res.body?.error || JSON.stringify(res.body);
    throw new Error(`Failed to release task ${args.task_id}: ${errMsg}`);
  }

  return { released: true, taskId: args.task_id, ...res.body };
}

// --- extend_lease ---
async function executeExtendLease(args) {
  if (!args.task_id) throw new Error('"task_id" is required.');

  const res = await taskcoreRequest("POST", `/tasks/${args.task_id}/extend-lease`, {
    durationMs: args.duration_ms,
  });

  if (res.status >= 400) {
    const errMsg = res.body?.message || res.body?.error || JSON.stringify(res.body);
    throw new Error(`Failed to extend lease for task ${args.task_id}: ${errMsg}`);
  }

  return { extended: true, taskId: args.task_id, ...res.body };
}

// --- report_cost ---
async function executeReportCost(args) {
  if (!args.task_id) throw new Error('"task_id" is required.');
  if (args.amount == null) throw new Error('"amount" is required.');

  const res = await taskcoreRequest("POST", `/tasks/${args.task_id}/cost`, {
    amount: args.amount,
  });

  if (res.status >= 400) {
    const errMsg = res.body?.message || res.body?.error || JSON.stringify(res.body);
    throw new Error(`Failed to report cost for task ${args.task_id}: ${errMsg}`);
  }

  return { reported: true, taskId: args.task_id, ...res.body };
}

// --- MCP Protocol Handler ---
function handleRequest(request) {
  const { method, id } = request;

  switch (method) {
    case "initialize":
      return {
        jsonrpc: "2.0",
        id,
        result: {
          protocolVersion: "2024-11-05",
          capabilities: { tools: {} },
          serverInfo: {
            name: "openclaw-tools",
            version: "3.0.0",
          },
        },
      };

    case "notifications/initialized":
      return null;

    case "tools/list":
      return {
        jsonrpc: "2.0",
        id,
        result: { tools: TOOLS },
      };

    case "tools/call":
      return "async";

    case "ping":
      return { jsonrpc: "2.0", id, result: {} };

    default:
      return {
        jsonrpc: "2.0",
        id,
        error: { code: -32601, message: `Method not found: ${method}` },
      };
  }
}

function executeReportIncidentTool(args) {
  const incId = appendIncident({
    severity: args.severity,
    category: args.category,
    summary: args.summary,
    detail: args.detail || null,
    tags: args.tags || [],
    parent_id: args.parent_incident_id || null,
    source: "mcp-agent",
    detection: "agent",
  });

  if (incId) {
    return { incident_id: incId, status: "recorded", message: `Incident ${incId} recorded.` };
  }
  return { status: "deduped", message: "Duplicate incident within 5min window — skipped." };
}

const TOOL_HANDLERS = {
  delegate: async (args) => {
    if (!args.title || !args.task) throw new Error('Both "title" and "task" are required.');
    return executeDelegateTool(args);
  },
  list_available_tasks: async (args) => executeListAvailableTasks(args),
  claim_task: async (args) => executeClaimTask(args),
  complete_task: async (args) => executeCompleteTask(args),
  submit_for_review: async (args) => executeSubmitForReview(args),
  block_task: async (args) => executeBlockTask(args),
  release_task: async (args) => executeReleaseTask(args),
  extend_lease: async (args) => executeExtendLease(args),
  report_cost: async (args) => executeReportCost(args),
  report_incident: (args) => {
    if (!args.severity || !args.category || !args.summary) {
      throw new Error('"severity", "category", and "summary" are required.');
    }
    return executeReportIncidentTool(args);
  },
};

async function handleToolCall(request) {
  const { params, id } = request;
  const toolName = params?.name;
  const toolArgs = params?.arguments || {};

  try {
    const handler = TOOL_HANDLERS[toolName];
    if (!handler) {
      throw new Error(`Unknown tool: ${toolName}. Available: ${Object.keys(TOOL_HANDLERS).join(", ")}.`);
    }
    const result = await handler(toolArgs);
    return {
      jsonrpc: "2.0",
      id,
      result: {
        content: [{ type: "text", text: JSON.stringify(result, null, 2) }],
      },
    };
  } catch (err) {
    return {
      jsonrpc: "2.0",
      id,
      result: {
        content: [
          { type: "text", text: JSON.stringify({ error: err.message }) },
        ],
        isError: true,
      },
    };
  }
}

// --- Main: stdio MCP transport ---
const rl = createInterface({ input: process.stdin, terminal: false });

rl.on("line", (line) => {
  const trimmed = line.trim();
  if (!trimmed) return;

  let request;
  try {
    request = JSON.parse(trimmed);
  } catch {
    process.stderr.write(`[mcp-server] Invalid JSON: ${trimmed.slice(0, 100)}\n`);
    return;
  }

  if (request.method === "tools/call") {
    handleToolCall(request).then((response) => {
      process.stdout.write(JSON.stringify(response) + "\n");
    }).catch((err) => {
      process.stdout.write(JSON.stringify({
        jsonrpc: "2.0",
        id: request.id,
        result: {
          content: [{ type: "text", text: JSON.stringify({ error: String(err) }) }],
          isError: true,
        },
      }) + "\n");
    });
  } else {
    const response = handleRequest(request);
    if (response && response !== "async") {
      process.stdout.write(JSON.stringify(response) + "\n");
    }
  }
});

rl.on("close", () => {
  process.exit(0);
});

process.stderr.write("[mcp-server] OpenClaw MCP server started (v7 — autonomous agent tools: claim/complete/block/release)\n");
