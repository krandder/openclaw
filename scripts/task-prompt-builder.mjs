#!/usr/bin/env node
/**
 * Task Prompt Builder
 *
 * Builds system prompts for dispatched agents. Two modes:
 * - "work"   — prompt for the assignee to do the task
 * - "review" — prompt for the reviewer to verify completed work
 *
 * Usage:
 *   node task-prompt-builder.mjs --task-id 502 --mode work
 *   node task-prompt-builder.mjs --task-id 502 --mode review
 *
 * Reads task from tasks.json, reads AGENTS.md for workspace conventions,
 * and outputs the prompt to stdout.
 */

import { readFileSync, existsSync } from "node:fs";
import { resolve, dirname } from "node:path";
import { parseArgs } from "node:util";

const WORKSPACE = process.env.OPENCLAW_STATE_DIR || `${process.env.HOME}/.openclaw/workspace`;
const TASKS_FILE = `${WORKSPACE}/.taskmaster/tasks/tasks.json`;
const AGENTS_MD = `${WORKSPACE}/AGENTS.md`;

function loadTask(taskId) {
  const raw = readFileSync(TASKS_FILE, "utf-8");
  const data = JSON.parse(raw);
  const tasks = Array.isArray(data) ? data : data.master?.tasks || [];
  return tasks.find((t) => t.id === taskId) || null;
}

function loadAgentsMd() {
  if (existsSync(AGENTS_MD)) {
    return readFileSync(AGENTS_MD, "utf-8");
  }
  return null;
}

function buildWorkPrompt(task) {
  const agentsMd = loadAgentsMd();
  const lines = [];

  lines.push(`# Task T${task.id}: ${task.title}`);
  lines.push("");
  lines.push(`**Priority:** ${task.priority || "medium"}`);
  lines.push(`**Status:** in_progress`);

  // RACI fields — only show non-null ones
  if (task.assignee) lines.push(`**Assignee:** ${task.assignee} (you)`);
  if (task.reviewer) lines.push(`**Reviewer:** ${task.reviewer}`);
  if (task.consulted) lines.push(`**Consulted:** ${task.consulted} (ask if blocked)`);

  lines.push("");
  lines.push("## Task Description");
  lines.push("");
  lines.push(task.description || task.title);

  // Workspace conventions
  if (agentsMd) {
    lines.push("");
    lines.push("## Workspace Conventions (from AGENTS.md)");
    lines.push("");
    lines.push(agentsMd);
  }

  // CLI commands for status updates
  lines.push("");
  lines.push("## Reporting Status");
  lines.push("");
  lines.push("When you finish your work, mark the task for review:");
  lines.push("```bash");
  lines.push(`python3 ${WORKSPACE}/scripts/task_update.py \\`);
  lines.push(`  --task-id ${task.id} --status review \\`);
  lines.push(`  --evidence "What was done, which files were changed, how to verify"`);
  lines.push("```");
  lines.push("");
  lines.push("If you get stuck or need input:");
  lines.push("```bash");
  lines.push(`python3 ${WORKSPACE}/scripts/task_update.py \\`);
  lines.push(`  --task-id ${task.id} --status blocked \\`);
  lines.push(`  --blocker "What you need and who can help"`);
  lines.push("```");

  // Behavioral rules
  lines.push("");
  lines.push("## Rules");
  lines.push("");
  lines.push("1. **Stay focused** — complete this task and only this task.");
  lines.push("2. **Be ephemeral** — you are a single-turn worker. Do your work, report status, and exit.");
  lines.push("3. **Evidence matters** — when marking review, include enough detail for the reviewer to verify without re-reading everything.");
  lines.push("4. **Don't guess** — if requirements are unclear, mark blocked with a clear question rather than making wrong assumptions.");
  lines.push(`5. **Task ID** — always reference T${task.id} in your status updates.`);

  return lines.join("\n");
}

function buildReviewPrompt(task) {
  const lines = [];

  lines.push(`# Review Task T${task.id}: ${task.title}`);
  lines.push("");
  lines.push(`**Priority:** ${task.priority || "medium"}`);
  lines.push(`**Assignee:** ${task.assignee || "unknown"}`);
  lines.push(`**Reviewer:** ${task.reviewer || "you"} (you)`);

  lines.push("");
  lines.push("## Original Task Description");
  lines.push("");
  lines.push(task.description || task.title);

  // Evidence from the assignee's work
  if (task.evidence) {
    lines.push("");
    lines.push("## Assignee's Evidence");
    lines.push("");
    lines.push(task.evidence);
  }

  lines.push("");
  lines.push("## Your Job");
  lines.push("");
  lines.push("Review the work done by the assignee. Verify that:");
  lines.push("1. The task description and acceptance criteria are met");
  lines.push("2. The changes are correct and complete");
  lines.push("3. No obvious bugs, security issues, or regressions were introduced");
  lines.push("");
  lines.push("### If the work is acceptable:");
  lines.push("```bash");
  lines.push(`python3 ${WORKSPACE}/scripts/task_update.py \\`);
  lines.push(`  --task-id ${task.id} --status done \\`);
  lines.push(`  --evidence "Reviewed and approved: [brief summary of what was verified]"`);
  lines.push("```");
  lines.push("");
  lines.push("### If the work needs fixes:");
  lines.push("```bash");
  lines.push(`python3 ${WORKSPACE}/scripts/task_update.py \\`);
  lines.push(`  --task-id ${task.id} --status pending \\`);
  lines.push(`  --evidence "Rejected: [what needs to be fixed and why]"`);
  lines.push("```");

  lines.push("");
  lines.push("## Rules");
  lines.push("");
  lines.push("1. **Don't rubber-stamp** — actually verify the work.");
  lines.push("2. **Be specific** — if rejecting, explain exactly what's wrong and what to fix.");
  lines.push("3. **Be ephemeral** — review, report your verdict, and exit.");
  lines.push(`4. **Task ID** — always reference T${task.id} in your status updates.`);

  return lines.join("\n");
}

function main() {
  const { values } = parseArgs({
    options: {
      "task-id": { type: "string" },
      mode: { type: "string", default: "work" },
    },
  });

  const taskId = parseInt(values["task-id"], 10);
  const mode = values.mode;

  if (!taskId || isNaN(taskId)) {
    process.stderr.write("Error: --task-id is required\n");
    process.exit(1);
  }

  if (!["work", "review"].includes(mode)) {
    process.stderr.write('Error: --mode must be "work" or "review"\n');
    process.exit(1);
  }

  const task = loadTask(taskId);
  if (!task) {
    process.stderr.write(`Error: Task ${taskId} not found in ${TASKS_FILE}\n`);
    process.exit(1);
  }

  const prompt = mode === "work" ? buildWorkPrompt(task) : buildReviewPrompt(task);
  process.stdout.write(prompt);
}

main();
