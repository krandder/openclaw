# Task Dashboard smoke tests

This repo includes a small smoke test script for the Taskmaster dashboard server.

## Prereqs

- Dashboard running (default): `http://127.0.0.1:3000`
- Optional: you know the configured `DASH_TOKEN` for POST endpoints.

## Run

```bash
./scripts/task_dashboard_smoke.sh
```

With token checks enabled:

```bash
BASE_URL=http://127.0.0.1:3000 DASH_TOKEN="<your-token>" ./scripts/task_dashboard_smoke.sh
```

## What it checks

- `GET /api/state.json` returns JSON with expected top-level keys.
- If `DASH_TOKEN` is provided:
  - `POST /api/task/1/note` with a wrong token returns 401.
  - `POST /api/task/1/note` with a correct token returns 400 for an empty note (auth passes, no writes).
