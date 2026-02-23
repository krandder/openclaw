# LessWrong Corpus Pipeline Plan

## A) Scope + Compliance Contract (T410)

### Allowed scope
- Public LessWrong post pages and public comment threads.
- Public metadata needed for provenance: URL, slug, author handle (as published), timestamps, tags, canonical links.
- Content snapshots strictly for internal research/indexing pipeline in this workspace.

### Disallowed scope
- Login-gated/private content, drafts, account pages, settings, moderation/admin endpoints.
- Aggressive crawling or endpoint probing beyond normal read access.
- Any action that attempts to bypass robots, auth, or rate controls.

### Crawl safety constraints
- Respect robots.txt and published Terms of Service at run time.
- Default low request rate (single worker, conservative delay between requests).
- Backoff on HTTP 429/5xx and stop on repeated throttling.
- Deterministic user-agent string for transparent identification.

### Data handling + provenance
- Every captured record stores source URL, fetched_at, source timestamp (if present), and content hash.
- Keep raw capture immutable; downstream transforms are derived artifacts.
- Include attribution fields so generated summaries can cite original URLs.

### First execution slice delivered
- Parent task T368 was split into T410–T413.
- This document is the acceptance artifact for T410 (scope/compliance checklist + source contract).

## B) Child execution roadmap
1. T411: build fetcher + normalized raw capture with dedup/cursors.
2. T412: build transform + chunked searchable index artifacts.
3. T413: run verification matrix and publish ops runbook.
