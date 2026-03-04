#!/usr/bin/env node

const fs = require('fs/promises');

function parsePriceToNumber(priceText) {
  if (!priceText) return null;
  const cleaned = String(priceText).replace(/R\$\s*/i, '').replace(/\./g, '').replace(',', '.').trim();
  const n = Number(cleaned);
  return Number.isFinite(n) ? n : null;
}

function brl(n) {
  return n.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
}

function escapePipe(text) {
  return String(text ?? '').replace(/\|/g, '\\|');
}

async function generateReport(inputPath, outputPath) {
  const data = JSON.parse(await fs.readFile(inputPath, 'utf-8'));

  let lines = [];
  lines.push('# Comparativo de preços (Pão de Açúcar + Carrefour + Amazon)');
  lines.push('');
  lines.push(`Gerado em: ${new Date().toISOString()}`);
  lines.push('');

  let total = 0;
  const notFound = [];

  for (const entry of data) {
    lines.push(`## ${entry.query}`);
    lines.push('');
    lines.push('| Loja | Produto encontrado | Preço | Disponível | Link |');
    lines.push('|---|---|---:|:---:|---|');

    for (const r of entry.results) {
      lines.push(
        `| ${escapePipe(r.store)} | ${escapePipe(r.product || '-') } | ${escapePipe(r.price || '-')} | ${r.available ? '✅' : '❌'} | ${r.url ? `[abrir](${r.url})` : '-'} |`
      );
    }

    if (entry.bestPrice && entry.bestPrice.price != null) {
      total += Number(entry.bestPrice.price);
      lines.push('');
      lines.push(`**Melhor preço:** ${entry.bestPrice.store} — ${brl(Number(entry.bestPrice.price))}`);
    } else {
      notFound.push(entry.query);
      lines.push('');
      lines.push('**Melhor preço:** não encontrado');
      lines.push('Sugestão: tentar variações de busca (marca, peso, unidade).');
    }

    lines.push('');
  }

  lines.push('---');
  lines.push('');
  lines.push(`## Total estimado (somando melhores preços): ${brl(total)}`);
  lines.push('');

  if (notFound.length) {
    lines.push('## Itens não encontrados');
    lines.push('');
    for (const q of notFound) {
      lines.push(`- ${q} (tentar termos alternativos: singular/plural, marca, peso)`);
    }
  }

  await fs.writeFile(outputPath, lines.join('\n'), 'utf-8');
}

if (require.main === module) {
  const inputPath = process.argv[2] || '/home/ubuntu/.openclaw/workspace/personal/precos-mercado-completo.json';
  const outputPath = process.argv[3] || '/home/ubuntu/.openclaw/workspace/personal/comparativo-precos.md';
  generateReport(inputPath, outputPath)
    .then(() => console.log(`Report saved to ${outputPath}`))
    .catch((err) => {
      console.error(err);
      process.exit(1);
    });
}

module.exports = { generateReport, parsePriceToNumber };
