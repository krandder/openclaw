# GOLD / GMRO M2 Database

## Overview

GMRO M2 is a trading scenario simulation platform used by GOLD (Kelvin's investment partnership with Ie Chul Oh and José Benfati). Hermes provides SQL query access for PnL/drawdown analysis via the "bot" Telegram group.

## Database Connection

- **Host**: `177.154.180.250`
- **Port**: `5432`
- **Database**: `gmro_m2`
- **User**: `kelvinbot`
- **Password**: `eeH1eek0`
- **Access**: Read-only (SELECT only, no CREATE/INSERT)
- **Env vars**: `GMRO_PGHOST`, `GMRO_PGPORT`, `GMRO_PGDATABASE`, `GMRO_PGUSER`, `GMRO_PGPASSWORD` in `secrets.env`

## Key Tables

### `m2_cenarios` (scenarios)
Main table. Each row is a trading scenario with performance metrics.
- `id` (int) — primary key
- `iduniverso` (int) — FK to `m2_universos`
- `numero` (int) — scenario number
- `contratos` (int) — number of contracts
- `pnl` (numeric) — profit/loss
- `risco` (numeric) — risk metric
- `sharpe` (numeric) — Sharpe ratio
- `trades_apr` (int) — trades (approx)
- `trades_ioc` (int) — trades IOC
- `descricao` (text) — description
- `status` (text) — scenario status
- `drawdown` (numeric) — drawdown value
- `mcdd_dd_max` (numeric) — max drawdown (Monte Carlo)
- `mcdd_dd_min` (numeric) — min drawdown (Monte Carlo)
- `parametros_str` (text) — parameter string (key=value pairs)

### `m2_universos` (universes)
Groups of scenarios.
- `id`, `nome` (name), other metadata

### `m2_cenario_parametros` (scenario parameters)
Structured parameters per scenario.

### `m2_cenario_dia` (scenario daily data)
Daily P&L/position data per scenario.

### `m2_cenario_dia_dados` (scenario daily detail data)
Granular daily data points.

### `m2_cenario_dia_dados2` (scenario daily detail data v2)
Secondary granular data table.

### `m2_cenario_dia_dados_json` (scenario daily data JSON)
JSON-formatted daily data.

### `m2_parametros` (parameters reference)
Master parameter definitions.

## Common Queries

Ie Chul and José typically ask for:
- **PnL/drawdown ratios** — filtering scenarios by performance thresholds
- **Universe comparison** — comparing scenario groups
- **Parameter analysis** — which parameter combinations yield best Sharpe/drawdown
- **Top scenarios** — ranked by PnL, Sharpe, or PnL/drawdown ratio

Example query pattern:
```sql
SELECT numero, pnl, drawdown, pnl/NULLIF(drawdown,0) as pnl_dd_ratio, sharpe
FROM m2_cenarios
WHERE iduniverso = <id>
ORDER BY pnl/NULLIF(drawdown,0) DESC
LIMIT 20;
```

## History

- **Feb 24, 2026**: Hermes first got access ("Acesso funcionando!"). Ie Chul tested queries.
- **Late Feb 2026**: Access likely lost due to config resets (git reset --hard wiping env vars).
- **Mar 4, 2026**: Credentials re-documented from group chat history via MTProto.

## Usage in Telegram

The "bot" group (`-1003747485194`) is where Ie Chul and José interact with Hermes for database queries. Hermes should be ready to execute SQL against this database when asked by either of them.

## Connection Method

Use `psql` or Python `psycopg2` to query. Example:
```bash
PGHOST=177.154.180.250 PGPORT=5432 PGDATABASE=gmro_m2 PGUSER=kelvinbot PGPASSWORD=eeH1eek0 psql -c "SELECT COUNT(*) FROM m2_cenarios;"
```
