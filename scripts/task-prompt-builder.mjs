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
import { execSync } from "node:child_process";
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

/**
 * Load CEO-specific context: library_mind.md and CEO MEMORY.md.
 * Only included when the task assignee is "ceo".
 */
function loadCeoContext() {
  const sections = [];

  const libraryMind = `${WORKSPACE}/data/library/library_mind.md`;
  if (existsSync(libraryMind)) {
    sections.push("## Library Awareness (library_mind.md)\n\n" + readFileSync(libraryMind, "utf-8"));
  }

  const ceoMemory = `${WORKSPACE}/agents/ceo/MEMORY.md`;
  if (existsSync(ceoMemory)) {
    sections.push("## CEO Strategic Context (MEMORY.md)\n\n" + readFileSync(ceoMemory, "utf-8"));
  }

  return sections.length > 0 ? sections.join("\n\n") : null;
}

/**
 * Get git diff for a task's changes. Tries two strategies:
 * 1. Commits tagged with T{id} prefix in commit message
 * 2. Time-window diff since lastDispatchedAt
 * Returns null if no diff available.
 */
function getTaskDiff(task) {
  const MAX_DIFF_CHARS = 8000; // Cap diff size to avoid blowing up context

  try {
    // Strategy A: commits tagged with the task ID
    const grepPattern = `T${task.id}[^0-9]`;
    const commits = execSync(
      `cd ${WORKSPACE} && git log --all --oneline --grep="${grepPattern}" --format="%H" 2>/dev/null`,
      { encoding: "utf-8", timeout: 5000 }
    ).trim();

    if (commits) {
      const shas = commits.split("\n").filter(Boolean);
      const oldest = shas[shas.length - 1];
      const newest = shas[0];
      try {
        let diff = execSync(
          `cd ${WORKSPACE} && git diff ${oldest}^..${newest} --stat 2>/dev/null`,
          { encoding: "utf-8", timeout: 5000, maxBuffer: 1024 * 1024 }
        ).trim();

        // Also get the actual diff (truncated)
        const fullDiff = execSync(
          `cd ${WORKSPACE} && git diff ${oldest}^..${newest} 2>/dev/null`,
          { encoding: "utf-8", timeout: 5000, maxBuffer: 1024 * 1024 }
        ).trim();

        if (fullDiff.length > MAX_DIFF_CHARS) {
          diff += "\n\n" + fullDiff.slice(0, MAX_DIFF_CHARS) + "\n\n... (diff truncated, review changed files directly)";
        } else if (fullDiff) {
          diff += "\n\n" + fullDiff;
        }
        return diff || null;
      } catch (_) {
        return null;
      }
    }
  } catch (_) {
    // git grep failed, try strategy B
  }

  try {
    // Strategy B: uncommitted changes in workspace (most agent work is uncommitted)
    const diff = execSync(
      `cd ${WORKSPACE} && git diff --stat 2>/dev/null`,
      { encoding: "utf-8", timeout: 5000, maxBuffer: 1024 * 1024 }
    ).trim();

    if (diff) {
      const fullDiff = execSync(
        `cd ${WORKSPACE} && git diff 2>/dev/null`,
        { encoding: "utf-8", timeout: 5000, maxBuffer: 1024 * 1024 }
      ).trim();

      let result = "Note: showing all uncommitted workspace changes (may include work from other tasks).\n\n" + diff;
      if (fullDiff.length > MAX_DIFF_CHARS) {
        result += "\n\n" + fullDiff.slice(0, MAX_DIFF_CHARS) + "\n\n... (diff truncated)";
      } else if (fullDiff) {
        result += "\n\n" + fullDiff;
      }
      return result;
    }
  } catch (_) {
    // no diff available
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
  if (Array.isArray(task.informed) && task.informed.length > 0) {
    lines.push(`**Informed:** ${task.informed.join(", ")}`);
  }

  lines.push("");
  lines.push("## Task Description");
  lines.push("");
  lines.push(task.description || task.title);

  // Prior evidence / review feedback (critical for reject→fix cycles)
  if (task.evidence) {
    lines.push("");
    lines.push("## Prior Evidence & Review Feedback");
    lines.push("");
    lines.push("This task has previous work and/or reviewer feedback. Read carefully — if the reviewer rejected your prior work, address their specific concerns.");
    lines.push("");
    lines.push(task.evidence);
  }

  // Workspace conventions
  if (agentsMd) {
    lines.push("");
    lines.push("## Workspace Conventions (from AGENTS.md)");
    lines.push("");
    lines.push(agentsMd);
  }

  // CEO-specific context (library awareness + strategic memory)
  if (task.assignee === "ceo") {
    const ceoContext = loadCeoContext();
    if (ceoContext) {
      lines.push("");
      lines.push(ceoContext);
    }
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
  const assignee = String(task.assignee || "").toLowerCase();
  const isCodeTask = assignee === "coder" || assignee === "coder-lite";

  const acceptanceCriteria = Array.isArray(task.acceptanceCriteria)
    ? task.acceptanceCriteria.filter((line) => typeof line === "string" && line.trim())
    : [];

  const checklistTemplate = {
    deliverableExists: {
      verdict: "pass",
      evidence: "What files/changes were checked and found to exist",
      comment: "Optional context",
    },
    criteriaAlignment: {
      verdict: "pass",
      evidence: "How work matches task description",
      comment: "Optional context",
    },
    evidenceAccuracy: {
      verdict: "pass",
      evidence: "Whether provided evidence matches actual diff/files",
      comment: "Optional context",
    },
  };
  if (isCodeTask) {
    checklistTemplate.testsPass = {
      verdict: "pass",
      evidence: "Test command/output or reason why not applicable",
      comment: "Optional context",
    };
    checklistTemplate.noRegressions = {
      verdict: "pass",
      evidence: "Checks for obvious bugs/regressions",
      comment: "Optional context",
    };
    checklistTemplate.codeQuality = {
      verdict: "pass",
      evidence: "Readability/organization/edge-case handling",
      comment: "Optional context",
    };
  }

  lines.push(`# Review Task T${task.id}: ${task.title}`);
  lines.push("");
  lines.push(`**Priority:** ${task.priority || "medium"}`);
  lines.push(`**Assignee:** ${task.assignee || "unknown"}`);
  lines.push(`**Reviewer:** ${task.reviewer || "you"} (you)`);

  lines.push("");
  lines.push("## Original Task Description");
  lines.push("");
  lines.push(task.description || task.title);

  if (acceptanceCriteria.length > 0) {
    lines.push("");
    lines.push("## Acceptance Criteria");
    lines.push("");
    for (const criterion of acceptanceCriteria) {
      lines.push(`- ${criterion}`);
    }
  }

  // Evidence from the assignee's work
  if (task.evidence) {
    lines.push("");
    lines.push("## Assignee's Evidence");
    lines.push("");
    lines.push(task.evidence);
  }

  // Git diff — actual code changes for the reviewer to inspect
  const diff = getTaskDiff(task);
  if (diff) {
    lines.push("");
    lines.push("## Code Changes (git diff)");
    lines.push("");
    lines.push("```diff");
    lines.push(diff);
    lines.push("```");
  }

  lines.push("");
  lines.push("## Review Checklist (REQUIRED)");
  lines.push("");
  lines.push("Output your review as a JSON block in `review-checklist` fences.");
  lines.push("Required fields for this task:");
  lines.push("- deliverableExists: pass|fail|skip|concern");
  lines.push("- criteriaAlignment: pass|fail|skip|concern");
  lines.push("- evidenceAccuracy: pass|fail|skip|concern");
  if (isCodeTask) {
    lines.push("- testsPass: pass|fail|skip|concern");
    lines.push("- noRegressions: pass|fail|skip|concern");
    lines.push("- codeQuality: pass|fail|skip|concern");
  }
  lines.push('Each item must include: {"verdict": "pass|fail|skip|concern", "evidence": "what checked", "comment": "optional"}.');
  lines.push("```review-checklist");
  lines.push(JSON.stringify(checklistTemplate, null, 2));
  lines.push("```");

  lines.push("");
  lines.push("### If the work is acceptable:");
  lines.push("```bash");
  lines.push(`python3 ${WORKSPACE}/scripts/task_update.py \\`);
  lines.push(`  --task-id ${task.id} --status done \\`);
  lines.push('  --evidence "```review-checklist\n<paste_review_checklist_json_here>\n```"');
  lines.push("```");

  lines.push("");
  lines.push("### If the work needs fixes:");
  lines.push("```bash");
  lines.push(`python3 ${WORKSPACE}/scripts/task_update.py \\`);
  lines.push(`  --task-id ${task.id} --status pending \\`);
  lines.push('  --evidence "```review-checklist\n<paste_review_checklist_json_here>\n```"');
  lines.push("```");

  lines.push("");
  lines.push("## Rules");
  lines.push("");
  lines.push("1. **Don't rubber-stamp** — include a valid, complete `review-checklist` block.");
  lines.push("2. **Check quality** — comment on code organization, naming, and potential regressions in checklist evidence/comments.");
  lines.push("3. **Be specific** — if rejecting, explain exactly what's wrong, which files/lines, and what to fix.");
  lines.push("4. **Be ephemeral** — review, report your verdict, and exit.");
  lines.push(`5. **Task ID** — always reference T${task.id} in your status updates.`);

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
