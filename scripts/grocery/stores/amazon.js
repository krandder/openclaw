const STORE = 'Amazon';

function normalizeSpaces(text) {
  return (text || '').replace(/\s+/g, ' ').trim();
}

function parsePriceFromText(text) {
  const m = /R\$\s*\d{1,3}(?:\.\d{3})*,\d{2}/.exec(text || '');
  return m ? normalizeSpaces(m[0]).replace(/\u00a0/g, ' ') : null;
}

module.exports = {
  id: 'amazon',
  store: STORE,
  buildUrl(query) {
    return `https://www.amazon.com.br/s?k=${encodeURIComponent(query)}`;
  },
  async extract(page) {
    const card = page.locator('div[data-component-type="s-search-result"]').first();
    const count = await page.locator('div[data-component-type="s-search-result"]').count();

    if (!count) {
      const body = await page.locator('body').innerText();
      const blocked = /captcha|digite os caracteres|robot|robô|acesso negado/i.test(body);
      return {
        productName: null,
        price: null,
        available: false,
        note: blocked ? 'blocked' : 'no-results',
      };
    }

    const productName = normalizeSpaces((await card.locator('h2 span').first().innerText()) || '');
    let price = null;

    try {
      const rawPrice = await card.locator('.a-price .a-offscreen').first().innerText();
      price = parsePriceFromText(rawPrice);
    } catch (_) {
      const txt = await card.innerText();
      price = parsePriceFromText(txt);
    }

    return {
      productName: productName || null,
      price,
      available: !!price,
      note: price ? 'ok' : 'price-not-found',
    };
  },
  parsePriceFromText,
};
