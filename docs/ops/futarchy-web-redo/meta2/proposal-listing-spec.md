# WEBREDO-M2-05 — Proposal Listing Specification

Date: 2026-02-26 UTC  
Task: T643  
Parent: T597 (META-2)

## Objective

Define the canonical proposal listing surface so governance operators, moderators, and auditors can find, filter, and act on proposals with deterministic sort/filter semantics, predictable pagination, and resilient empty/error/loading states. The list must feel snappy, explainable, and responsive across desktop and narrow viewports.

---

## 1) Deterministic sort + filter semantics

- **Stateful sort keys (stable tie-breakers):** default sort is `priorityScore desc`, then `stateEnteredAt desc`, then `proposalId asc` to guarantee rows never flip when multiple proposals share the same urgency values. Other permitted sorts (`stateEnteredAt`, `resolvedAt`, `urgency`, `marketLiquidity`) all include deterministic tie-breakers (e.g., fallback to `proposalId`).
- **Filter scopes:** support boolean toggles for `submitted`, `evaluating`, `settled`, `contested`, plus multi-select chips for organizations, tags, and associated markets. Combined filters create an AND clause; the UI clearly enumerates active filters with removable chips.
- **Search box:** must support tokenized search against proposal ID, title, organization, and maker metadata. Search and filters compose deterministically: when a filter or search term changes, the backend returns sorted results honoring the current sort key and the deterministic tie-breakers.
- **Predefined views:** include `My Drafts`, `High Urgency`, and `Audit Trail` saved filters. Switching views applies a deterministic set of filters/sorts; the UI always displays the active view name plus applied overrides.
- **Filter persistence:** active filters, search query, and sort selection persist in the URL hash so sharing/refreshing the page reconstructs the exact state.

---

## 2) Listing layout and controls

- **Primary columns:** `Proposal ID + Title`, `State`, `Priority / Score`, `Owner / Organization`, `Linked Market`, `Freshness`, `Next Action ETA`, `Outcome Status` (if settled), `Actions`.
- **Row affordances:** clicking a row opens the proposal detail timeline (T644) in a side panel. The `Actions` column includes `Open market`, `Share link`, and `Escalate issue` buttons; each button is role-guarded, and disabled states include tooltips explaining the restriction.
- **Freshness + health pills:** each row shows freshness badges (`Fresh`, `Degraded`, `Stale`) with exact lag values, plus alert icons for blocked/overdue items.
- **Responsive stacking:** on narrow viewports (< 720px), collapse columns into two tiers—main info (ID, title, state, freshness) and metadata stack (owner, ETA, actions). Rows expand to reveal hidden fields.
- **Row virtualization/paging:** by default, the table pages in `pageSize=25`. On desktop, allow a `Load more` button to append the next page while retaining deterministic sorting; on mobile, use infinite scroll with the same pagination contract (fetch next page when within 3 rows of bottom) but still requesting discrete pages. All pagination requests include `cursor` tokens so duplicates are avoided even if the user switches filters mid-stream.
- **Filters panel:** toggles and search live above the table, with a `Clear filters` action. The panel includes a `Last refreshed` timestamp and a manual `Refresh` button (rate-limited via `refreshCooldownSec`).

---

## 3) Loading / empty / error states

- **Loading:** show a scaffold skeleton table with shimmer rows and a subtle spinner in the refresh button when the first page is loading. While additional pages load (`Load more` or infinite scroll), show a compact progress bar at the bottom of the table.
- **Empty results:** if no proposals match the current filters, display a friendly message with icons, a short explanation, and three quick actions: `Reset filters`, `Create a proposal` (if permitted), and `Report an issue` (links to incident workflow). For search-specific empties, highlight the search term and suggest relaxing filters.
- **Error handling:** if the backend call fails, overlay the table with a retry card that explains the failure (e.g., `Network error`, `Timeout`). Include `Retry`, `Fallback to cached results (if available)`, and `Contact operators` actions. The retry button respects exponential backoff but also allows a manual override for operators with `admin` role.
- **Partial data:** if some rows failed to load (e.g., a row references a missing market), render a placeholder row explaining the missing data but still render the rest of the list. Include a `Report data issue` link on that row.

---

## 4) Pagination + performance constraints

- **Cursor-based pagination:** backend API accepts `limit`, `cursor`, and `sort` params. The UI always sends the current deterministic sort key and resets the cursor when filters/search change. `limit` defaults to 25 and maxes at 50 to keep responses snappy.
- **Performance budgets:** initial page load P95 ≤ 1.8s, subsequent filter/sort changes ≤ 800ms, `Load more` adds ≤ 500ms per request. Use incremental rendering (table virtualization) to keep initial paint fast even when the API returns 50 rows.
- **Cache hints:** the client caches the last loaded page (per sort/filter state) for 60 seconds; switching back to a previously visited filter state within that window shows cached rows instantly while refreshing in the background.
- **Responsiveness:** ensure the layout reflows smoothly for viewports down to 360px width. Buttons and touch targets remain ≥ 48px. Table header sticks to the top when scrolling long lists so sort controls stay visible.
- **Accessibility:** table rows must be keyboard-navigable; filter chips can be removed via keyboard; loading spinners include ARIA labels such as `loading proposals`.

---

## 5) Backend data contract

The listing API returns:

```
{
  proposals: [
    {
      proposalId,
      title,
      organizationId,
      ownerId,
      state,
      stateEnteredAt,
      priorityScore,
      linkedMarketId,
      marketStatus,
      freshness: {status, registryLagSec, lastUpdatedAt},
      outcomeStatus,
      nextActionETA,
      tags: [],
      stageFlags: {snapshotLinked, waitingForReview, contested},
      auditRef,
      resolvedAt (optional),
      cachedPayoutHash (optional)
    }
  ],
  cursor,
  totalCount (approximate),
  sortKey,
  filtersApplied,
  cacheMeta
}
```

Filters and search terms are echoed back verbatim to enable deterministic replay of the request (recorded in telemetry). If `totalCount` is unavailable (e.g., due to live data), the UI shows `>500` with a tooltip explaining the estimate.

---

## 6) Telemetry and acceptance mapping

- **Events:** `proposalListing.rendered`, `proposalListing.filterApplied`, `proposalListing.sortChanged`, `proposalListing.emptyStateViewed`, `proposalListing.errorRetryAttempt`.
- **KPIs:** filter+sort change latency, empty-state conversion (how often `Reset filters` is clicked), pagination error rate, mobile responsiveness score (target < 15% jitter). 

### Acceptance mapping
- **Deterministic sort/filter semantics:** Sections 1 and 2 define stable sort keys, persistent filters, and URL state so order is reproducible.  
- **Empty/error/loading states:** Section 3 documents skeleton loaders, actionable empties, and retry/error cards.  
- **Pagination and responsiveness constraints:** Section 2 (layout/paging) plus Section 4 (performance + responsiveness) cover the required acceptance criteria.
