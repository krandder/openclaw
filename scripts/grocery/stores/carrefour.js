const STORE = 'Carrefour';

function normalizeSpaces(text) {
  return (text || '').replace(/\s+/g, ' ').trim();
}

function parsePriceFromText(text) {
  const m = /R\$\s*\d{1,3}(?:\.\d{3})*,\d{2}/.exec(text || '');
  return m ? normalizeSpaces(m[0]) : null;
}

module.exports = {
  id: 'carrefour',
  store: STORE,
  buildUrl(query) {
    return `https://mercado.carrefour.com.br/busca/${encodeURIComponent(query)}`;
  },
  async extract(page) {
    const card = page.locator('[data-testid*="product"]').first();
    const cardCount = await page.locator('[data-testid*="product"]').count();

    if (!cardCount) {
      const body = await page.locator('body').innerText();
      const blocked = /captcha|acesso negado|não foi possível|forbidden|access denied/i.test(body);
      return {
        productName: null,
        price: null,
        available: false,
        note: blocked ? 'blocked' : 'no-results',
      };
    }

    const text = await card.innerText();
    const lines = text
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter(Boolean);

    const productName = lines.find((l) => !/^R\$/.test(l) && !/adicionar|%|kg|unidade/i.test(l)) || lines[0] || null;

    const prices = [...text.matchAll(/R\$\s*\d{1,3}(?:\.\d{3})*,\d{2}/g)].map((x) => normalizeSpaces(x[0]));
    const price = prices.length ? prices[prices.length - 1] : null; // preço final costuma ser o último no card

    return {
      productName: normalizeSpaces(productName),
      price,
      available: true,
      note: 'ok',
    };
  },
  parsePriceFromText,
};
