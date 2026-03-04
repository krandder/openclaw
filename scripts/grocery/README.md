# Scraper de preços de mercado (multi-loja)

Protótipo Playwright em modo headless para comparar preços entre:
- Pão de Açúcar (`paodeacucar.com`)
- Carrefour (`mercado.carrefour.com.br`)
- Amazon Brasil (`amazon.com.br`)

## Estrutura

```text
scripts/grocery/
  scraper.js
  compare.js
  stores/
    pao-de-acucar.js
    carrefour.js
    amazon.js
```

## Saídas

- JSON completo: `personal/precos-mercado-completo.json`
- Relatório comparativo: `personal/comparativo-precos.md`
- Screenshots: `personal/screenshots/*.png`

## Pré-requisitos

```bash
cd /home/ubuntu/.openclaw/workspace/scripts/grocery
npm install
PLAYWRIGHT_BROWSERS_PATH=/home/ubuntu/.openclaw/workspace/.pw-browsers npx playwright install chromium
```

## Rodar comparação multi-mercado

```bash
cd /home/ubuntu/.openclaw/workspace/scripts/grocery
npm run run:multi
```

## Compatibilidade com comando antigo (T737)

O arquivo `pao-de-acucar-prices.js` foi mantido como wrapper e executa o fluxo multi-mercado.

```bash
npm run run:pao
```

## Formato JSON

```json
[
  {
    "query": "granola mae terra cacau",
    "results": [
      {
        "store": "Carrefour",
        "product": "...",
        "price": "R$ 12,99",
        "available": true,
        "url": "https://..."
      }
    ],
    "bestPrice": {
      "store": "Carrefour",
      "price": 12.99
    }
  }
]
```

## Notas

- User-agent realista e delays curtos para reduzir bloqueios anti-bot.
- Se uma loja bloquear (captcha/challenge), o resultado da loja é marcado em `note`.
- O relatório markdown soma os melhores preços por item para gerar total estimado.
