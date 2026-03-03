# Busca de preços no Pão de Açúcar (Playwright)

Script headless para buscar produtos em `paodeacucar.com` e extrair:
- nome do produto encontrado,
- preço,
- disponibilidade (heurística),
- URL da busca.

## Arquivos

- Script: `scripts/grocery/pao-de-acucar-prices.js`
- Saída JSON: `personal/precos-pao-de-acucar.json`
- Screenshots: `personal/screenshots/*.png`

## Pré-requisitos

No diretório `scripts/grocery`, instalar dependências:

```bash
cd /home/ubuntu/.openclaw/workspace/scripts/grocery
npm install
PLAYWRIGHT_BROWSERS_PATH=/home/ubuntu/.openclaw/workspace/.pw-browsers npx playwright install chromium
```

## Rodar

```bash
cd /home/ubuntu/.openclaw/workspace/scripts/grocery
PLAYWRIGHT_BROWSERS_PATH=/home/ubuntu/.openclaw/workspace/.pw-browsers node pao-de-acucar-prices.js
```

## Estrutura de saída

```json
[
  {
    "query": "leite integral",
    "productName": "Leite Integral JUSSARA Garrafa 1 Litro",
    "price": "R$ 4,39",
    "available": true,
    "url": "https://www.paodeacucar.com/busca?terms=leite%20integral",
    "note": "ok"
  }
]
```

## Notas técnicas

- Usa Chromium em modo headless via Playwright.
- Aplica user-agent realista e pequenos delays para reduzir bloqueio anti-bot.
- A extração é baseada em texto renderizado da página (mais resiliente a mudanças de DOM).
- Se houver bloqueio/captcha, o item é marcado com `note` indicando falha (`blocked`/`price-not-found`/`error`).
