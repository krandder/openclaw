#!/usr/bin/env node

const fs = require('fs/promises');
const path = require('path');
const { chromium } = require('playwright');

const QUERIES = [
  'leite integral',
  'banana',
  'granola mae terra cacau',
  'iogurte vidaveg',
  'frutas congeladas',
];

const OUTPUT_JSON = '/home/ubuntu/.openclaw/workspace/personal/precos-pao-de-acucar.json';
const SCREENSHOT_DIR = '/home/ubuntu/.openclaw/workspace/personal/screenshots';

const USER_AGENT =
  'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36';

function normalizeSpaces(text) {
  return text.replace(/\s+/g, ' ').trim();
}

function parseResultFromBodyText(bodyText) {
  const text = bodyText || '';
  const normalized = normalizeSpaces(text);

  const blocked =
    /altcha|verify|captcha|bot|acesso negado|access denied/i.test(normalized) &&
    !/\bR\$\s*\d/.test(normalized);

  if (/nenhum produto|sem resultados|não encontramos/i.test(normalized)) {
    return {
      productName: null,
      price: null,
      available: false,
      reason: 'no-results',
      blocked,
    };
  }

  const priceLineRegex = /R\$\s*\d{1,3}(?:\.\d{3})*,\d{2}/g;
  const match = priceLineRegex.exec(text);

  if (!match) {
    return {
      productName: null,
      price: null,
      available: false,
      reason: blocked ? 'blocked' : 'price-not-found',
      blocked,
    };
  }

  const price = normalizeSpaces(match[0]);
  const after = text.slice(match.index + match[0].length);

  // Heurística: primeira linha não vazia após preço tende a ser o nome do produto
  const lines = after
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean)
    .filter((l) => !/^R\$\s*/.test(l));

  const rejectName = /^(leve\s*\d+\s*pague\s*\d+|\d+\s*%|oferta|promo|\/?\s*unidade\b|\/?\s*kg\b)/i;
  let productName =
    lines.find((line) => line.length > 2 && !rejectName.test(line) && /[a-zà-ú]/i.test(line)) || null;

  if (productName) {
    productName = normalizeSpaces(productName);
  }

  const unavailableNear = /indisponível|esgotado|sem estoque/i.test(
    text.slice(Math.max(0, match.index - 120), match.index + 500)
  );

  return {
    productName,
    price,
    available: !unavailableNear,
    reason: 'ok',
    blocked,
  };
}

async function ensureDirs() {
  await fs.mkdir(path.dirname(OUTPUT_JSON), { recursive: true });
  await fs.mkdir(SCREENSHOT_DIR, { recursive: true });
}

async function runSingleQuery(query) {
  const searchUrl = `https://www.paodeacucar.com/busca?terms=${encodeURIComponent(query)}`;
  const screenshotPath = path.join(
    SCREENSHOT_DIR,
    `${query
      .toLowerCase()
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-+|-+$/g, '')}.png`
  );

  let browser;
  try {
    browser = await chromium.launch({
      headless: true,
      args: ['--no-sandbox', '--disable-dev-shm-usage'],
    });

    const context = await browser.newContext({
      userAgent: USER_AGENT,
      locale: 'pt-BR',
      viewport: { width: 1366, height: 2000 },
    });

    const page = await context.newPage();
    await page.goto(searchUrl, { waitUntil: 'domcontentloaded', timeout: 120000 });
    await page.waitForTimeout(5500);

    const bodyText = await page.locator('body').innerText();
    const parsed = parseResultFromBodyText(bodyText);

    await page.screenshot({ path: screenshotPath, fullPage: false });
    await context.close();

    return {
      query,
      productName: parsed.productName,
      price: parsed.price,
      available: parsed.available,
      url: searchUrl,
      note: parsed.reason,
    };
  } catch (error) {
    return {
      query,
      productName: null,
      price: null,
      available: false,
      url: searchUrl,
      note: `error: ${error.message}`,
    };
  } finally {
    if (browser) {
      try {
        await browser.close();
      } catch (_) {}
    }
  }
}

async function run() {
  await ensureDirs();

  const results = [];

  for (const query of QUERIES) {
    const result = await runSingleQuery(query);
    results.push(result);
    await new Promise((resolve) => setTimeout(resolve, 1400 + Math.floor(Math.random() * 800)));
  }

  await fs.writeFile(OUTPUT_JSON, JSON.stringify(results, null, 2), 'utf-8');

  const successCount = results.filter((r) => r.price).length;
  console.log(`Done. ${successCount}/${results.length} queries with extracted price.`);
  console.log(`Output: ${OUTPUT_JSON}`);
}

run().catch((err) => {
  console.error(err);
  process.exit(1);
});
