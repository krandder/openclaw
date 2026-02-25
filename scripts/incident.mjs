/**
 * Shared incident emitter (Node.js) — append structured incidents to daily JSONL files.
 *
 * Usage:
 *   import { appendIncident } from "./incident.mjs";
 *   const id = appendIncident({ severity: "error", category: "agent-crash", summary: "..." });
 */

import { readFileSync, writeFileSync, mkdirSync, openSync, writeSync, closeSync, existsSync, constants } from "node:fs";
import { join, dirname } from "node:path";

const WORKSPACE = process.env.OPENCLAW_STATE_DIR || `${process.env.HOME}/.openclaw/workspace`;
const INCIDENTS_DIR = join(WORKSPACE, "data", "incidents");

const VALID_SEVERITIES = new Set(["critical", "error", "warning", "info"]);
const VALID_CATEGORIES = new Set([
  "agent-crash", "agent-timeout", "agent-error", "tool-failure",
  "task-blocked", "retry-exhausted", "rate-limit", "context-overflow",
  "deploy-failure", "health-check-fail", "connectivity", "pairing-failure",
  "data-inconsistency", "performance", "security", "config-error",
  "resource-exhaustion", "delivery-failure", "unexpected-behavior",
]);

const DEDUP_WINDOW_MS = 300_000; // 5 minutes
const DEDUP_TAIL_LINES = 20;

function rand5() {
  const chars = "abcdefghijklmnopqrstuvwxyz0123456789";
  let s = "";
  for (let i = 0; i < 5; i++) s += chars[Math.floor(Math.random() * chars.length)];
  return s;
}

function dedupCheck(filepath, source, category, summary) {
  try {
    if (!existsSync(filepath)) return false;
    const content = readFileSync(filepath, "utf-8");
    const lines = content.trim().split("\n").slice(-DEDUP_TAIL_LINES);
    const now = Date.now();
    for (let i = lines.length - 1; i >= 0; i--) {
      try {
        const rec = JSON.parse(lines[i]);
        if (rec.source === source && rec.category === category && rec.summary === summary) {
          const recTs = new Date(rec.ts).getTime();
          if (now - recTs < DEDUP_WINDOW_MS) return true;
        }
      } catch {}
    }
  } catch {}
  return false;
}

/**
 * @param {Object} opts
 * @param {string} opts.severity - critical|error|warning|info
 * @param {string} opts.category - incident category
 * @param {string} opts.summary - short description
 * @param {string} [opts.source] - component name
 * @param {string} [opts.detection] - auto|agent
 * @param {string} [opts.detail] - extended description
 * @param {Object} [opts.context] - structured context
 * @param {string} [opts.chain_id] - links cascading incidents
 * @param {string} [opts.parent_id] - the incident that caused this one
 * @param {string[]} [opts.tags] - tags
 * @returns {string|null} incident ID or null if deduped
 */
export function appendIncident({
  severity,
  category,
  summary,
  source = null,
  detection = "auto",
  detail = null,
  context = null,
  chain_id = null,
  parent_id = null,
  tags = [],
} = {}) {
  if (!VALID_SEVERITIES.has(severity)) severity = "info";
  if (!VALID_CATEGORIES.has(category)) category = "unexpected-behavior";

  const now = new Date();
  const dateStr = now.toISOString().slice(0, 10);
  const timeStr = now.toISOString().slice(11, 19).replace(/:/g, "");
  const incId = `inc_${dateStr.replace(/-/g, "")}_${timeStr}_${rand5()}`;
  const src = source || process.env.INCIDENT_SOURCE || "unknown";

  mkdirSync(INCIDENTS_DIR, { recursive: true });
  const filepath = join(INCIDENTS_DIR, `${dateStr}.jsonl`);

  if (dedupCheck(filepath, src, category, summary)) return null;

  const record = {
    id: incId,
    ts: now.toISOString(),
    severity,
    category,
    source: src,
    detection,
    summary,
    detail,
    context,
    chain_id,
    parent_id,
    tags: tags || [],
    resolved: false,
    resolved_at: null,
    resolved_by: null,
  };

  const line = JSON.stringify(record) + "\n";

  // O_APPEND for atomic multi-process writes
  const fd = openSync(filepath, constants.O_WRONLY | constants.O_CREAT | constants.O_APPEND, 0o644);
  try {
    writeSync(fd, line);
  } finally {
    closeSync(fd);
  }

  return incId;
}
