#!/usr/bin/env node
/**
 * OpenClaw MCP Server
 *
 * Single tool: `delegate`. Creates a tracked task in tasks.json.
 * The task executor daemon handles dispatch.
 *
 * Protocol: MCP over stdio (JSON-RPC 2.0, one JSON object per line)
 */

import { readFileSync, writeFileSync, existsSync, renameSync, mkdirSync } from "node:fs";
import { createInterface } from "node:readline";

// --- Config ---
const WORKSPACE = process.env.OPENCLAW_STATE_DIR || `${process.env.HOME}/.openclaw/workspace`;
const TASKS_FILE = `${WORKSPACE}/.taskmaster/tasks/tasks.json`;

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
          description:
            'Agent to assign: "coder" for code changes, "analyst" for research, "coder-lite" for simple tasks, "orchestrator" for complex multi-step work. When set, the executor daemon dispatches automatically.',
          enum: ["coder", "analyst", "coder-lite", "orchestrator"],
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
          enum: ["orchestrator", "hermes", "human"],
        },
        consulted: {
          type: "string",
          description:
            "Agent to ask if the assignee gets blocked. Shown in the agent's task prompt.",
          enum: ["analyst", "orchestrator", "hermes"],
        },
      },
      required: ["title", "task"],
    },
  },
];

// --- Task Helpers ---
function loadTasks() {
  try {
    if (!existsSync(TASKS_FILE)) {
      // Initialize tasks file
      const dir = TASKS_FILE.replace(/\/[^/]+$/, "");
      mkdirSync(dir, { recursive: true });
      const initial = { master: { tasks: [] } };
      writeFileSync(TASKS_FILE, JSON.stringify(initial, null, 2) + "\n");
      return { data: initial, tasks: [] };
    }
    const raw = readFileSync(TASKS_FILE, "utf-8");
    const data = JSON.parse(raw);
    if (Array.isArray(data)) {
      return { data, tasks: data };
    }
    const tasks = data.master?.tasks || [];
    return { data, tasks };
  } catch (err) {
    return { data: { master: { tasks: [] } }, tasks: [] };
  }
}

function saveTasksAtomic(data) {
  const tmp = TASKS_FILE + ".tmp";
  writeFileSync(tmp, JSON.stringify(data, null, 2) + "\n");
  renameSync(tmp, TASKS_FILE);
}

// --- Tool Execution ---
function executeDelegateTool(args) {
  const { data, tasks } = loadTasks();
  const maxId = tasks.reduce((max, t) => Math.max(max, t.id || 0), 0);
  const now = new Date().toISOString();

  const newTask = {
    id: maxId + 1,
    title: args.title,
    description: args.task || "",
    status: "pending",
    priority: args.priority || "medium",
    assignee: args.assignee || null,
    reviewer: args.reviewer || null,
    consulted: args.consulted || null,
    dependencies: [],
    subtasks: [],
    metadata: {
      createdAt: now,
      createdBy: "delegate",
      label: `T${maxId + 1}`,
    },
  };

  tasks.push(newTask);

  if (Array.isArray(data)) {
    // flat list — already mutated
  } else {
    data.master.tasks = tasks;
  }

  saveTasksAtomic(data);

  return {
    taskId: newTask.id,
    status: "pending",
    assignee: newTask.assignee,
    priority: newTask.priority,
    message: newTask.assignee
      ? `Task T${newTask.id} created. The executor will dispatch ${newTask.assignee} automatically.`
      : `Task T${newTask.id} created (unassigned). Assign an agent to dispatch.`,
  };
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
            version: "2.0.0",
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

function handleToolCall(request) {
  const { params, id } = request;
  const toolName = params?.name;
  const toolArgs = params?.arguments || {};

  try {
    if (toolName !== "delegate") {
      throw new Error(`Unknown tool: ${toolName}. Only "delegate" is available.`);
    }

    if (!toolArgs.title || !toolArgs.task) {
      throw new Error('Both "title" and "task" are required.');
    }

    const result = executeDelegateTool(toolArgs);
    return {
      jsonrpc: "2.0",
      id,
      result: {
        content: [
          {
            type: "text",
            text: JSON.stringify(result, null, 2),
          },
        ],
      },
    };
  } catch (err) {
    return {
      jsonrpc: "2.0",
      id,
      result: {
        content: [
          {
            type: "text",
            text: JSON.stringify({ error: err.message }),
          },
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
    const response = handleToolCall(request);
    process.stdout.write(JSON.stringify(response) + "\n");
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

process.stderr.write("[mcp-server] OpenClaw MCP server started (v2 — delegate only)\n");
