#!/usr/bin/env node

/**
 * Shared utilities for grocery purchase automation.
 * Handles browser lifecycle, screenshots, approval gates, and error recovery.
 */

const fs = require('fs/promises');
const path = require('path');
const { chromium } = require('playwright');

const PW_BROWSERS = '/home/ubuntu/.openclaw/workspace/.pw-browsers';
const SCREENSHOT_DIR = '/home/ubuntu/.openclaw/workspace/personal/screenshots/purchase';
const STATE_DIR = '/home/ubuntu/.openclaw/workspace/credentials';
const ORDERS_FILE = '/home/ubuntu/.openclaw/workspace/personal/grocery-orders.json';

const USER_AGENT =
  'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36';

/**
 * Launch a browser with optional saved state (cookies/localStorage).
 */
async function launchBrowser(storeId, { headless = true } = {}) {
  const statePath = path.join(STATE_DIR, `browser-state-${storeId}.json`);
  let storageState;

  try {
    await fs.access(statePath);
    storageState = statePath;
    console.log(`[${storeId}] Loading saved browser state from ${statePath}`);
  } catch {
    console.log(`[${storeId}] No saved browser state, starting fresh`);
  }

  const browser = await chromium.launch({
    headless,
    args: ['--no-sandbox', '--disable-dev-shm-usage'],
  });

  const contextOpts = {
    userAgent: USER_AGENT,
    locale: 'pt-BR',
    viewport: { width: 1366, height: 900 },
    ...(storageState ? { storageState } : {}),
  };

  const context = await browser.newContext(contextOpts);
  const page = await context.newPage();

  return { browser, context, page };
}

/**
 * Save browser state (cookies + localStorage) for future sessions.
 */
async function saveBrowserState(context, storeId) {
  const statePath = path.join(STATE_DIR, `browser-state-${storeId}.json`);
  await fs.mkdir(path.dirname(statePath), { recursive: true });
  await context.storageState({ path: statePath });
  console.log(`[${storeId}] Browser state saved to ${statePath}`);
}

/**
 * Take a named screenshot and return the file path.
 */
async function screenshot(page, name) {
  await fs.mkdir(SCREENSHOT_DIR, { recursive: true });
  const filename = `${Date.now()}-${name}.png`;
  const filepath = path.join(SCREENSHOT_DIR, filename);
  await page.screenshot({ path: filepath, fullPage: false });
  console.log(`[screenshot] ${filepath}`);
  return filepath;
}

/**
 * Approval gate — writes a request file and waits for approval.
 * In practice, the orchestrating agent reads this and sends it to the human.
 *
 * For now, this just logs the approval request and exits with a special code
 * so the caller knows to pause and request human input.
 */
async function requestApproval(stage, details) {
  const approvalFile = path.join(SCREENSHOT_DIR, `approval-${stage}.json`);
  const request = {
    stage,
    details,
    requestedAt: new Date().toISOString(),
    status: 'pending',
  };
  await fs.writeFile(approvalFile, JSON.stringify(request, null, 2), 'utf-8');
  console.log(`\n⚠️  APPROVAL REQUIRED: ${stage}`);
  console.log(`Details: ${JSON.stringify(details, null, 2)}`);
  console.log(`Approval file: ${approvalFile}`);
  console.log('Set status to "approved" in the file to continue, or "rejected" to abort.\n');
  return approvalFile;
}

/**
 * Track an order after successful purchase.
 */
async function trackOrder(order) {
  let orders = { orders: [] };
  try {
    orders = JSON.parse(await fs.readFile(ORDERS_FILE, 'utf-8'));
  } catch {
    // fresh file
  }
  orders.orders.push({
    ...order,
    placedAt: new Date().toISOString(),
    status: 'confirmed',
    statusHistory: [{ status: 'confirmed', at: new Date().toISOString() }],
  });
  await fs.writeFile(ORDERS_FILE, JSON.stringify(orders, null, 2), 'utf-8');
  console.log(`Order tracked: ${order.id} at ${order.store}`);
}

/**
 * Random delay to mimic human behavior.
 */
function humanDelay(minMs = 800, maxMs = 2000) {
  const ms = minMs + Math.floor(Math.random() * (maxMs - minMs));
  return new Promise((resolve) => setTimeout(resolve, ms));
}

module.exports = {
  launchBrowser,
  saveBrowserState,
  screenshot,
  requestApproval,
  trackOrder,
  humanDelay,
  SCREENSHOT_DIR,
  STATE_DIR,
  ORDERS_FILE,
};
