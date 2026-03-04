#!/usr/bin/env node

/**
 * Grocery purchase recommendation engine.
 *
 * Takes scraped price data and produces an optimized purchase plan
 * that minimizes total cost while respecting delivery fees and minimums.
 *
 * Usage:
 *   node recommend.js [input.json] [output.json]
 *
 * Defaults:
 *   input:  personal/precos-mercado-completo.json
 *   output: personal/purchase-plan.json
 */

const fs = require('fs/promises');

// Store policies for São Paulo delivery
const STORE_POLICIES = {
  'Pão de Açúcar': {
    freeDeliveryMin: 199,
    deliveryFee: 14.90,
    deliveryTime: '4h express',
    paymentDiscount: 'Pix',
    priority: 1, // prefer for fresh items
  },
  Carrefour: {
    freeDeliveryMin: 150,
    deliveryFee: 12.90,
    deliveryTime: '1-3h via app',
    paymentDiscount: null,
    priority: 2,
  },
  Amazon: {
    freeDeliveryMin: 0, // free with Prime
    deliveryFee: 0,
    deliveryTime: '1-5 days',
    paymentDiscount: null,
    priority: 3, // prefer for non-perishable
  },
};

// Price similarity threshold: if prices within 10%, prefer consolidation
const CONSOLIDATION_THRESHOLD = 0.10;

function parsePriceToNumber(priceText) {
  if (!priceText) return null;
  const cleaned = String(priceText)
    .replace(/R\$\s*/i, '')
    .replace(/\./g, '')
    .replace(',', '.')
    .trim();
  const n = Number(cleaned);
  return Number.isFinite(n) ? n : null;
}

function brl(n) {
  return n.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
}

function buildPlan(data) {
  // Step 1: For each item, find all available prices
  const itemAssignments = [];

  for (const entry of data) {
    const available = entry.results
      .filter((r) => r.available && r.price)
      .map((r) => ({
        ...r,
        priceNum: parsePriceToNumber(r.price),
      }))
      .filter((r) => r.priceNum != null)
      .sort((a, b) => a.priceNum - b.priceNum);

    if (!available.length) {
      itemAssignments.push({
        query: entry.query,
        assigned: null,
        reason: 'not-found',
        options: [],
      });
      continue;
    }

    itemAssignments.push({
      query: entry.query,
      assigned: null, // will be set in optimization step
      options: available,
      cheapest: available[0],
    });
  }

  // Step 2: Initial assignment — cheapest store per item
  for (const item of itemAssignments) {
    if (item.cheapest) {
      item.assigned = item.cheapest;
    }
  }

  // Step 3: Consolidation — if an item is within threshold of cheapest,
  // and another store already has more items, prefer that store
  const storeCounts = {};
  for (const item of itemAssignments) {
    if (item.assigned) {
      storeCounts[item.assigned.store] = (storeCounts[item.assigned.store] || 0) + 1;
    }
  }

  for (const item of itemAssignments) {
    if (!item.assigned || item.options.length < 2) continue;

    const cheapestPrice = item.cheapest.priceNum;

    for (const alt of item.options.slice(1)) {
      const priceDiff = (alt.priceNum - cheapestPrice) / cheapestPrice;
      if (priceDiff > CONSOLIDATION_THRESHOLD) break;

      // If alt store has more items already, consolidate there
      const currentCount = storeCounts[item.assigned.store] || 0;
      const altCount = storeCounts[alt.store] || 0;

      if (altCount > currentCount) {
        storeCounts[item.assigned.store]--;
        item.assigned = alt;
        item.reason = `consolidated (${brl(cheapestPrice)} → ${brl(alt.priceNum)}, +${(priceDiff * 100).toFixed(1)}%)`;
        storeCounts[alt.store] = (storeCounts[alt.store] || 0) + 1;
      }
    }
  }

  // Step 4: Group by store and calculate totals
  const storeOrders = {};
  for (const item of itemAssignments) {
    if (!item.assigned) continue;
    const store = item.assigned.store;
    if (!storeOrders[store]) {
      storeOrders[store] = {
        store,
        items: [],
        subtotal: 0,
        policy: STORE_POLICIES[store] || {},
      };
    }
    storeOrders[store].items.push({
      query: item.query,
      product: item.assigned.product,
      price: item.assigned.priceNum,
      url: item.assigned.url,
      reason: item.reason || 'cheapest',
    });
    storeOrders[store].subtotal += item.assigned.priceNum;
  }

  // Step 5: Calculate delivery fees
  for (const order of Object.values(storeOrders)) {
    const policy = order.policy;
    if (order.subtotal >= (policy.freeDeliveryMin || 0)) {
      order.deliveryFee = 0;
      order.deliveryNote = 'Free delivery';
    } else {
      order.deliveryFee = policy.deliveryFee || 0;
      order.deliveryNote = `Delivery fee: ${brl(order.deliveryFee)} (free above ${brl(policy.freeDeliveryMin)})`;
    }
    order.total = order.subtotal + order.deliveryFee;
    order.deliveryTime = policy.deliveryTime || 'unknown';
  }

  const notFound = itemAssignments.filter((i) => !i.assigned);
  const grandTotal = Object.values(storeOrders).reduce((sum, o) => sum + o.total, 0);

  return {
    date: new Date().toISOString(),
    orders: Object.values(storeOrders).sort((a, b) => b.total - a.total),
    notFound: notFound.map((i) => i.query),
    summary: {
      grandTotal,
      itemsAssigned: itemAssignments.filter((i) => i.assigned).length,
      itemsNotFound: notFound.length,
      storesUsed: Object.keys(storeOrders).length,
    },
  };
}

function formatPlanMarkdown(plan) {
  const lines = [];
  lines.push('# Purchase Plan');
  lines.push('');
  lines.push(`Generated: ${plan.date}`);
  lines.push('');

  for (const order of plan.orders) {
    lines.push(`## ${order.store} (${brl(order.total)})`);
    lines.push('');
    lines.push(`- **Items**: ${order.items.length}`);
    lines.push(`- **Subtotal**: ${brl(order.subtotal)}`);
    lines.push(`- **Delivery**: ${order.deliveryNote}`);
    lines.push(`- **Estimated time**: ${order.deliveryTime}`);
    lines.push('');

    for (const item of order.items) {
      lines.push(`- ${item.query}: **${brl(item.price)}** — ${item.product || 'N/A'}`);
    }
    lines.push('');
  }

  lines.push('---');
  lines.push('');
  lines.push(`## Total: ${brl(plan.summary.grandTotal)}`);
  lines.push(`- ${plan.summary.itemsAssigned} items across ${plan.summary.storesUsed} stores`);

  if (plan.notFound.length) {
    lines.push('');
    lines.push('## Items Not Found');
    for (const q of plan.notFound) {
      lines.push(`- ${q}`);
    }
  }

  return lines.join('\n');
}

async function main() {
  const inputPath =
    process.argv[2] || '/home/ubuntu/.openclaw/workspace/personal/precos-mercado-completo.json';
  const outputPath =
    process.argv[3] || '/home/ubuntu/.openclaw/workspace/personal/purchase-plan.json';
  const mdPath = outputPath.replace(/\.json$/, '.md');

  const data = JSON.parse(await fs.readFile(inputPath, 'utf-8'));
  const plan = buildPlan(data);

  await fs.writeFile(outputPath, JSON.stringify(plan, null, 2), 'utf-8');
  await fs.writeFile(mdPath, formatPlanMarkdown(plan), 'utf-8');

  console.log(`Plan saved to ${outputPath}`);
  console.log(`Markdown saved to ${mdPath}`);
  console.log('');
  console.log(`Total: ${brl(plan.summary.grandTotal)}`);
  console.log(`Items: ${plan.summary.itemsAssigned} assigned, ${plan.summary.itemsNotFound} not found`);
  console.log(`Stores: ${plan.orders.map((o) => `${o.store} (${brl(o.total)})`).join(', ')}`);
}

if (require.main === module) {
  main().catch((err) => {
    console.error(err);
    process.exit(1);
  });
}

module.exports = { buildPlan, formatPlanMarkdown, parsePriceToNumber, STORE_POLICIES };
