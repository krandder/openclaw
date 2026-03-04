const STORE = 'Pão de Açúcar';

function normalizeSpaces(text) {
  return (text || '').replace(/\s+/g, ' ').trim();
}

function parsePriceFromText(text) {
  const m = /R\$\s*\d{1,3}(?:\.\d{3})*,\d{2}/.exec(text || '');
  return m ? normalizeSpaces(m[0]) : null;
}

function parseResultFromBodyText(bodyText) {
  const text = bodyText || '';
  const normalized = normalizeSpaces(text);

  if (/nenhum produto|sem resultados|não encontramos/i.test(normalized)) {
    return { productName: null, price: null, available: false, note: 'no-results' };
  }

  const priceRegex = /R\$\s*\d{1,3}(?:\.\d{3})*,\d{2}/g;
  const match = priceRegex.exec(text);
  if (!match) {
    const blocked = /altcha|verify|captcha|bot|acesso negado|access denied/i.test(normalized);
    return { productName: null, price: null, available: false, note: blocked ? 'blocked' : 'price-not-found' };
  }

  const after = text.slice(match.index + match[0].length);
  const lines = after
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean)
    .filter((l) => !/^R\$\s*/.test(l));

  const rejectName = /^(leve\s*\d+\s*pague\s*\d+|\d+\s*%|oferta|promo|\/?\s*unidade\b|\/?\s*kg\b)/i;
  let productName = lines.find((line) => line.length > 2 && !rejectName.test(line) && /[a-zà-ú]/i.test(line)) || null;

  if (productName) productName = normalizeSpaces(productName);

  const unavailableNear = /indisponível|esgotado|sem estoque/i.test(
    text.slice(Math.max(0, match.index - 120), match.index + 500)
  );

  return {
    productName,
    price: normalizeSpaces(match[0]),
    available: !unavailableNear,
    note: 'ok',
  };
}

module.exports = {
  id: 'pao-de-acucar',
  store: STORE,
  buildUrl(query) {
    return `https://www.paodeacucar.com/busca?terms=${encodeURIComponent(query)}`;
  },
  async extract(page) {
    const text = await page.locator('body').innerText();
    return parseResultFromBodyText(text);
  },
  parsePriceFromText,
};
