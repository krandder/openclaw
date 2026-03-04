# Grocery price research — São Paulo (banana + leite integral)

**Checked on:** 2026-03-04 (UTC)  
**Delivery context observed in pages:** Bela Vista, São Paulo (CEP 01319-900 shown in Amazon pages)

## 1) Comparison table (3 stores)

| Store | Product | Exact listing | Price (R$) | Unit shown | Comparable price | Promo/discount | Source URL |
|---|---|---|---:|---|---:|---|---|
| Pão de Açúcar | Banana (prata) | Banana Prata Taeq 600g (Aprox. 4 a 5 Unid) | 9,02 | pack 600g | **15,03/kg** (calc.) | was **R$ 11,27** (-20% shown) | https://www.paodeacucar.com/produto/443283/banana-prata-taeq-600g-(aprox--4-a-5-unid) |
| Carrefour | Banana (prata) | Banana Prata Carrefour Aprox. 120g (estimado de cada banana) | 0,59 | unidade (~120g) | **4,99/kg** (shown) | was **R$ 1,55** (-62% shown) | https://mercado.carrefour.com.br/banana-prata-carrefour-aprox-120g-estimado-de-cada-banana-211427/p |
| Amazon.com.br / Amazon grocery (`i=alm`) | Banana (nanica/prata in natura) | **No in-category fresh banana result** | N/D | N/D | N/D | `Nenhum resultado ... na categoria especificada` for banana, banana prata, banana nanica | https://www.amazon.com.br/s?k=banana+prata&i=alm |
| Pão de Açúcar | Leite integral UHT 1L | Leite UHT Integral Qualitá Caixa com Tampa 1l | 3,89 | 1 L | **3,89/L** | was **R$ 4,69** (-17% shown) | https://www.paodeacucar.com/produto/164887/leite-uht-integral-qualita-caixa-com-tampa-1l |
| Carrefour | Leite integral UHT 1L | Leite Integral Carrefour 1L | 4,09 | 1 L | **4,09/L** | no discount shown on captured page | https://mercado.carrefour.com.br/leite-integral-carrefour-1l-5555043/p |
| Amazon.com.br / Amazon grocery (`i=alm`) | Leite integral UHT 1L | Betânia Leite UHT Integral 1L | 7,49 | 1 L | **7,49/L** | “Mais por Menos: 10% off em 10+ itens” shown | https://www.amazon.com.br/Leite-UHT-Integral-Edge-Bet%C3%A2nia/dp/B07RWDQWZM |

## 2) Recommendation

### Banana (fruta in natura)
- **Best price found:** **Carrefour** at **R$ 4,99/kg** (explicit kg price on product page).
- Pão de Açúcar sample (Taeq 600g) was **R$ 15,03/kg** equivalent.
- Amazon grocery flow (`i=alm`) did **not** return fresh banana in category for tested terms (`banana`, `banana prata`, `banana nanica`), so no valid Amazon in-natura banana price was comparable.

### Leite integral UHT 1L
- **Best price found:** **Pão de Açúcar** at **R$ 3,89/L**.
- Carrefour: **R$ 4,09/L**.
- Amazon: **R$ 7,49/L**.

## 3) Notes (availability / delivery / minimum)

- Prices in grocery apps vary by CEP, stock, and timeslot.
- Amazon `i=alm` shows location and “Chega em 15min”, but banana queries in that category returned “nenhum resultado” and then cross-department alternatives (processed banana products, seedlings, etc.), which are not comparable to fresh fruit.
- Delivery fee and minimum order were not consistently visible in fetched text snippets without checkout/cart flow; treat them as variable by basket and slot.

## 4) Source snippets used (for verification)

- **Pão banana:** listing `Banana Prata Taeq 600g...` with `R$ 9,02`, `-20%`, `R$ 11,27` on search results page.
  - https://www.paodeacucar.com/busca?terms=banana%20prata
- **Pão leite:** `Leite UHT Integral Qualitá Caixa com Tampa 1l` with `R$ 3,89`, `-17%`, `R$ 4,69`.
  - https://www.paodeacucar.com/busca?terms=leite%20integral%201l
- **Carrefour banana:** `R$ 1,55`, `-62%`, `R$ 0,59`, `R$ 4,99/kg`.
  - https://mercado.carrefour.com.br/banana-prata-carrefour-aprox-120g-estimado-de-cada-banana-211427/p
- **Carrefour leite:** `Leite Integral Carrefour 1L` with `R$ 4,09`.
  - https://mercado.carrefour.com.br/leite-integral-carrefour-1l-5555043/p
- **Amazon leite (`i=alm`):** `Betânia Leite UHT Integral 1L` with `R$7,49/l`.
  - https://www.amazon.com.br/s?k=leite+integral+1l&i=alm
- **Amazon banana (`i=alm`):**
  - `Nenhum resultado para banana na categoria especificada` — https://www.amazon.com.br/s?k=banana&i=alm
  - `Nenhum resultado para banana prata na categoria especificada` — https://www.amazon.com.br/s?k=banana+prata&i=alm
  - `Nenhum resultado para banana nanica na categoria especificada` — https://www.amazon.com.br/s?k=banana+nanica&i=alm
