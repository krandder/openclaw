#!/usr/bin/env node

const fs = require('fs/promises');
const path = require('path');
const { chromium } = require('playwright');

const pao = require('./stores/pao-de-acucar');
const carrefour = require('./stores/carrefour');
const amazon = require('./stores/amazon');
const { generateReport, parsePriceToNumber } = require('./compare');

const STORES = [pao, carrefour, amazon];
const QUERIES = [
  'leite integral',
  'banana',
  'granola mae terra cacau',
  'hersheys special dark cranberry',
  'frutas congeladas mix',
];

const OUTPUT_JSON = '/home/ubuntu/.openclaw/workspace/personal/precos-mercado-completo.json';
const OUTPUT_MD = '/home/ubuntu/.openclaw/workspace/personal/comparativo-precos.md';
const SCREENSHOT_DIR = '/home/ubuntu/.openclaw/workspace/personal/screenshots';

const USER_AGENT =
  'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36';

function slugify(v) {
  return String(v)
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '');
}

async function ensureDirs() {
  await fs.mkdir(path.dirname(OUTPUT_JSON), { recursive: true });
  await fs.mkdir(SCREENSHOT_DIR, { recursive: true });
}

async function scrapeStoreQuery(store, query) {
  const url = store.buildUrl(query);
  const shotPath = path.join(SCREENSHOT_DIR, `${slugify(query)}-${slugify(store.id)}.png`);

  let browser;
  let context;
  try {
    browser = await chromium.launch({
      headless: true,
      args: ['--no-sandbox', '--disable-dev-shm-usage'],
    });

    context = await browser.newContext({
      userAgent: USER_AGENT,
      locale: 'pt-BR',
      viewport: { width: 1366, height: 2000 },
    });

    const page = await context.newPage();
    await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 120000 });
    await page.waitForTimeout(4500 + Math.floor(Math.random() * 1800));

    const parsed = await store.extract(page);
    await page.screenshot({ path: shotPath, fullPage: false });

    return {
      store: store.store,
      product: parsed.productName,
      price: parsed.price,
      available: !!parsed.available,
      url,
      note: parsed.note || 'ok',
    };
  } catch (error) {
    return {
      store: store.store,
      product: null,
      price: null,
      available: false,
      url,
      note: `error: ${error.message}`,
    };
  } finally {
    if (context) {
      try { await context.close(); } catch (_) {}
    }
    if (browser) {
      try { await browser.close(); } catch (_) {}
    }
  }
}

function pickBestPrice(results) {
  const priced = results
    .map((r) => ({ ...r, priceNumber: parsePriceToNumber(r.price) }))
    .filter((r) => r.priceNumber != null);

  if (!priced.length) return null;

  priced.sort((a, b) => a.priceNumber - b.priceNumber);
  return { store: priced[0].store, price: priced[0].priceNumber };
}

async function run() {
  await ensureDirs();

  const all = [];

  for (const query of QUERIES) {
    const results = [];

    for (const store of STORES) {
      const r = await scrapeStoreQuery(store, query);
      results.push(r);
      await new Promise((resolve) => setTimeout(resolve, 900 + Math.floor(Math.random() * 1000)));
    }

    all.push({
      query,
      results,
      bestPrice: pickBestPrice(results),
    });
  }

  await fs.writeFile(OUTPUT_JSON, JSON.stringify(all, null, 2), 'utf-8');
  await generateReport(OUTPUT_JSON, OUTPUT_MD);

  const found = all.filter((x) => x.results.some((r) => !!r.price)).length;
  console.log(`Done. ${found}/${all.length} queries with at least one price.`);
  console.log(`JSON: ${OUTPUT_JSON}`);
  console.log(`MD:   ${OUTPUT_MD}`);
}

run().catch((err) => {
  console.error(err);
  process.exit(1);
});
