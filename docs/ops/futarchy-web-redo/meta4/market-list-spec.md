# WEBREDO-M4-02 — Market List & Sorting Specification

Date: 2026-02-26 UTC  
Task: T672  
Parent: T599 (META-4)

## Objective

Define deterministic market list behavior so operators can find markets by liquidity, volume, age, and status without surprises. Specify sorting formulas + tie-breakers, filter semantics, loading/error/empty states, and pagination/virtualization strategy for the Meta-4 surface.

---

## 1) Sorting formulas and tie-breakers

| Sort option | Formula | Tie-breaker chain |
|---|---|---|
| `liquidity` (default) | `depthWeightedLiquidity = onChainDepth > 0 ? depthValue : 0.8 * offchainDepth` with on-chain depth 2x weight | `volumeScore desc` → `age days asc` → `marketId asc` (to keep order stable) |
| `volume` | `volumeScore = rolling24hVolume * confidenceFactor` (confidence=0.9 when all sources agree, 0.7 if fallback) | `liquidity desc` → `age desc` → `marketId asc` |
| `age` | `ageScore = now - listedAt` (older first) | `liquidity desc` → `volume desc` → `marketId asc`[
| `status` | grouped order: `open`, `settling`, `resolved`, `contested` (sub-sort within group by liquidity) | `volume desc` → `age desc` → `marketId asc`

Each sort request returns `sortKey` and deterministic tie-breakers so clients can render stable sequences even when upstream metrics change simultaneously. Sorts that rely on stale data (e.g., missing liquidity) fall back to cached values with `confidence < 0.5` badges and emit `marketList.sort.fallback` telemetry.

Filters combine as an AND clause. Supported filters:
- `status` (multi-select), `marketType`, `organization`, `maker`, `timeWindow` (last 24h/7d/30d), `liquidity buckets` (high/medium/low), `visibility` (public/private).
- Search against `marketId`, `title`, `tags`, `description keywords`. Search tokens are normalized (lowercase, trimmed) so toggling filters keeps results deterministic.
- Applied filters appear as removable chips, with the backend echoing `filtersApplied` in responses for deterministic replay.

---

## 2) Loading / empty / error states

- **Loading:** show skeleton rows with shimmer placeholders for each column (liquidity, volume, age). The primary CTA area displays a `Loading markets` message and spinner. Pagination controls remain disabled until data arrives.
- **Empty results:** display friendly message (`No markets match those filters yet`) with suggestions: `Clear filters`, `Switch to status: open`, `Review market creation guide`. Include a small chart showing historical market creation rate to reassure users.
- **Error:** overlay the table with an error card when the API fails (network/timeout). Card shows `Retry` button, `View cached snapshot` (if available), and `Share error` link to automatically open incident workflow. Errors include `errorCode` and `lastAttempt` timestamp.
- **Partial load:** if some rows failed (e.g., missing liquidity), render fallback rows marked `Data unavailable` with `Report issue`. Remaining rows still display.

---

## 3) Pagination & virtualization strategy

- **Cursor pagination** (primary) with `limit` (default 25, max 50) and `cursor` tokens derived from last row's `sortValue` + `marketId`. Changing filters/sort resets the cursor.
- **Virtualization:** table uses windowed rendering on the client. Fetch ahead (1 page) when scrolling near bottom (within 5 rows). Virtualized rows keep sticky headers so columns align when scrolling.
- **Load more**: desktop shows `Load more markets` button at bottom; mobile uses infinite scroll with the same cursor logic. Both actions respect the deterministic sort/cursor contract to avoid duplicates/flapping.
- **Telemetry**: emit `marketList.page.fetched` with `sortKey`, `cursor`, `filterHash` to track pagination health.

---

## 4) Acceptance mapping

- **Sorting formulas & tie-breakers**: Section 1 gives formulas and deterministic tie-breakers per sort mode plus filter semantics.
- **Loading/error/empty states**: Section 2 spells out skeleton loaders, empty guidance, and error overlay actions.
- **Pagination/virtualization**: Section 3 documents cursor pagination, virtualization triggers, load more behavior, and telemetry.

---

## 5) Next steps

1. Implement backend `marketList` endpoint honoring sort/tie-break rules; return `filtersApplied`, `sortKey`, `cursor`, `confidence` metadata.
2. Build front-end table with virtualization, sticky headers, and stateful filters; include fallback/empty cards per Section 2.
3. Validate deterministic behavior via integration tests (simulate simultaneous data changes and confirm UI order stays stable).
