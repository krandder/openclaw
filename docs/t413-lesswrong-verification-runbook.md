# T413 — LessWrong Pipeline Verification Runbook + Ops Gate

## Purpose
Provide deterministic acceptance checks for the LessWrong corpus pipeline (fetch -> transform/index), plus freshness, rollback, and failure-signature guidance for operations.

## Pipeline components
- Fetch stage: `scripts/lesswrong_fetch_raw.py`
- Transform/index stage: `scripts/lesswrong_transform_index.py`
- Data root: `data/lesswrong`

## Acceptance gate (must pass all)

### 1) Fetch stage succeeds
Run:
```bash
python3 scripts/lesswrong_fetch_raw.py \
  --base-dir /home/ubuntu/.openclaw/workspace/data/lesswrong \
  --page-size 10 --max-pages 1
```
Pass criteria:
- Command exits 0.
- JSON summary prints `fetchedPosts/fetchedComments` and `wrotePosts/wroteComments`.
- `data/lesswrong/state.json` exists and updates `updatedAt` + cursors.

Failure signatures:
- `graphql_errors=...` -> GraphQL query/API contract drift.
- HTTP timeout/5xx/429 -> transient upstream or rate limiting.
- Empty writes for long periods with stale cursor -> likely ingestion stall.

### 2) Transform stage succeeds
Run:
```bash
python3 scripts/lesswrong_transform_index.py \
  --raw-dir /home/ubuntu/.openclaw/workspace/data/lesswrong/raw \
  --out-dir /home/ubuntu/.openclaw/workspace/data/lesswrong/index
```
Pass criteria:
- Command exits 0.
- `data/lesswrong/index/manifest.json` exists with non-zero `documents` and `chunks`.
- `corpus.jsonl`, `by_id.json`, `tokens.json` regenerated.

Failure signatures:
- JSON parse errors on raw files -> capture corruption.
- `documents=0`/`chunks=0` with non-empty raw -> transform logic regression.
- Hashes missing in manifest -> incomplete artifact write.

### 3) Quality spot-checks (content sanity)
Run:
```bash
python3 - <<'PY'
import json, pathlib
p=pathlib.Path('/home/ubuntu/.openclaw/workspace/data/lesswrong/index/corpus.jsonl')
rows=[]
with p.open() as f:
    for i,l in enumerate(f):
        if i>=5: break
        rows.append(json.loads(l))
print('sample_count',len(rows))
for r in rows:
    print(r['chunk_id'], bool(r.get('text')), r.get('pageUrl'))
PY
```
Pass criteria:
- Sample rows parse correctly.
- `chunk_id`, `text`, and `pageUrl` are present.
- Text is de-HTMLized and non-empty for sampled rows.

### 4) Freshness check
Run:
```bash
python3 - <<'PY'
import json, datetime
state=json.load(open('/home/ubuntu/.openclaw/workspace/data/lesswrong/state.json'))
updated=state['updatedAt']
now=datetime.datetime.now(datetime.timezone.utc)
ts=datetime.datetime.fromisoformat(updated.replace('Z','+00:00'))
print('updatedAt', updated)
print('age_minutes', round((now-ts).total_seconds()/60,2))
PY
```
Pass criteria:
- `age_minutes` within expected ingest cadence window.
- If outside window, flag as stale and re-run fetch stage.

## Rollback procedure
Use when new index is suspected bad/corrupt.

1. Backup current index before rerun:
```bash
ts=$(date -u +%Y%m%dT%H%M%SZ)
cp -r /home/ubuntu/.openclaw/workspace/data/lesswrong/index \
      /home/ubuntu/.openclaw/workspace/data/lesswrong/index.backup.$ts
```
2. Rebuild index from raw snapshots:
```bash
python3 scripts/lesswrong_transform_index.py
```
3. Compare manifest hashes/counts with known-good backup.
4. If regression confirmed, restore backup:
```bash
rm -rf /home/ubuntu/.openclaw/workspace/data/lesswrong/index
mv /home/ubuntu/.openclaw/workspace/data/lesswrong/index.backup.<KNOWN_GOOD_TS> \
   /home/ubuntu/.openclaw/workspace/data/lesswrong/index
```
5. Log incident in `TASK_LOG.md` and open/update incident in `5WHY.md` if recurring.

## Deterministic verification record (current run)
- Fetch run completed with non-zero intake/writes.
- Transform run completed with non-zero corpus:
  - `documents=97`
  - `chunks=748`
- Freshness marker from state:
  - `updatedAt=2026-02-18T13:49:53.902044Z`

## Ops gate decision rule
Promote this pipeline slice as operational only when all four checks pass in one run. If any check fails, status remains in-progress/blocked until corrected and re-verified.
