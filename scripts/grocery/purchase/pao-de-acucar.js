#!/usr/bin/env node

/**
 * Pão de Açúcar purchase automation.
 *
 * Flow:
 *   1. Open paodeacucar.com, check login status
 *   2. Set delivery CEP
 *   3. For each item: search → select product → add to cart
 *   4. Screenshot cart → request approval
 *   5. Proceed to checkout (on approval)
 *   6. Screenshot order summary → request final approval
 *   7. Place order (on final approval)
 *   8. Record order for tracking
 *
 * Usage:
 *   node pao-de-acucar.js --plan path/to/plan.json [--dry-run]
 *
 * The plan.json should contain the store's items from recommend.js output.
 */

const fs = require('fs/promises');
const {
  launchBrowser,
  saveBrowserState,
  screenshot,
  requestApproval,
  trackOrder,
  humanDelay,
} = require('./common');

const STORE_ID = 'pao-de-acucar';
const BASE_URL = 'https://www.paodeacucar.com';

async function checkLoginStatus(page) {
  await page.goto(BASE_URL, { waitUntil: 'domcontentloaded', timeout: 30000 });
  await humanDelay(2000, 3000);

  // Check if logged in by looking for account-related elements
  const accountLink = await page.locator('[data-testid="user-name"], .user-name, [href*="minha-conta"]').count();
  return accountLink > 0;
}

async function searchAndAddItem(page, query) {
  const searchUrl = `${BASE_URL}/busca?terms=${encodeURIComponent(query)}`;
  await page.goto(searchUrl, { waitUntil: 'domcontentloaded', timeout: 30000 });
  await humanDelay(3000, 5000);

  // Look for "Adicionar" or "Comprar" button on the first product card
  const addButtons = page.locator(
    'button:has-text("Adicionar"), button:has-text("Comprar"), [data-testid*="add"]'
  );
  const count = await addButtons.count();

  if (count === 0) {
    console.log(`  [!] No add button found for "${query}"`);
    return { success: false, query, reason: 'no-add-button' };
  }

  // Get product name before adding
  let productName = query;
  try {
    const firstProduct = page.locator('[data-testid*="product"] h3, .product-name').first();
    if ((await firstProduct.count()) > 0) {
      productName = (await firstProduct.innerText()).trim();
    }
  } catch {
    // keep query as name
  }

  // Click the first add button
  await addButtons.first().click();
  await humanDelay(1500, 2500);

  console.log(`  [+] Added: ${productName}`);
  return { success: true, query, product: productName };
}

async function getCartSummary(page) {
  // Navigate to cart
  await page.goto(`${BASE_URL}/carrinho`, { waitUntil: 'domcontentloaded', timeout: 30000 });
  await humanDelay(2000, 3000);

  const bodyText = await page.locator('body').innerText();

  // Extract total from cart page
  const totalMatch = /total.*?R\$\s*\d{1,3}(?:\.\d{3})*,\d{2}/i.exec(bodyText);
  const total = totalMatch ? totalMatch[0] : 'unknown';

  return { total, bodyText: bodyText.substring(0, 2000) };
}

async function run() {
  const args = process.argv.slice(2);
  const dryRun = args.includes('--dry-run');
  const planIdx = args.indexOf('--plan');
  const planPath = planIdx >= 0 ? args[planIdx + 1] : null;

  if (!planPath) {
    console.error('Usage: node pao-de-acucar.js --plan path/to/plan.json [--dry-run]');
    process.exit(1);
  }

  const plan = JSON.parse(await fs.readFile(planPath, 'utf-8'));
  const storeOrder = plan.orders?.find((o) => o.store === 'Pão de Açúcar');

  if (!storeOrder) {
    console.error('No Pão de Açúcar order found in plan');
    process.exit(1);
  }

  console.log(`\n=== Pão de Açúcar Purchase ===`);
  console.log(`Items: ${storeOrder.items.length}`);
  console.log(`Expected total: ${storeOrder.total}`);
  console.log(`Dry run: ${dryRun}`);
  console.log('');

  const { browser, context, page } = await launchBrowser(STORE_ID);

  try {
    // Step 1: Check login
    const loggedIn = await checkLoginStatus(page);
    if (!loggedIn) {
      console.log('[!] Not logged in. Please log in manually and save browser state.');
      console.log('    Run: node save-login.js pao-de-acucar');
      await screenshot(page, 'login-required');
      process.exit(2);
    }
    console.log('[ok] Logged in');

    // Step 2: Add items to cart
    const results = [];
    for (const item of storeOrder.items) {
      console.log(`\nSearching: ${item.query}`);
      const result = await searchAndAddItem(page, item.query);
      results.push(result);
      await humanDelay(1000, 2000);
    }

    const added = results.filter((r) => r.success).length;
    const failed = results.filter((r) => !r.success);
    console.log(`\n--- Cart Summary ---`);
    console.log(`Added: ${added}/${storeOrder.items.length}`);
    if (failed.length) {
      console.log(`Failed: ${failed.map((f) => f.query).join(', ')}`);
    }

    // Step 3: Screenshot cart
    const cartSummary = await getCartSummary(page);
    const cartScreenshot = await screenshot(page, 'cart-review');
    console.log(`Cart total: ${cartSummary.total}`);

    // Step 4: Request approval
    const approvalFile = await requestApproval('cart-review', {
      store: 'Pão de Açúcar',
      itemsAdded: added,
      itemsFailed: failed.length,
      cartTotal: cartSummary.total,
      screenshot: cartScreenshot,
      failedItems: failed,
    });

    if (dryRun) {
      console.log('\n[DRY RUN] Stopping before checkout.');
      await saveBrowserState(context, STORE_ID);
      return;
    }

    // In production: wait for approval file to be updated to "approved"
    // For now, we stop here and let the orchestrating agent handle the flow
    console.log('\n[PAUSED] Waiting for approval before checkout.');
    console.log(`Update ${approvalFile} with status: "approved" to continue.`);

  } finally {
    await browser.close();
  }
}

if (require.main === module) {
  run().catch((err) => {
    console.error(err);
    process.exit(1);
  });
}

module.exports = { checkLoginStatus, searchAndAddItem, getCartSummary };
