# WhatsApp thread summaries (T16)

Goal: maintain a rolling per-thread summary + extracted key facts in the local SQLite DB.

Storage:
- DB: `data/whatsapp/whatsapp.db`
- Table: `thread_summaries(thread_id, summary, key_facts, updated_at)`

Script (v1, heuristic, stdlib-only):
- `scripts/whatsapp_summaries.py`

## Run

Summarize all threads (most recent first):
```bash
./scripts/whatsapp_summaries.py
```

Summarize only the most recent 25 threads:
```bash
./scripts/whatsapp_summaries.py --max-threads 25
```

Summarize a specific thread:
```bash
./scripts/whatsapp_summaries.py --thread-id '<remoteJid>'
```

Get a JSON report of what was updated:
```bash
./scripts/whatsapp_summaries.py --json --max-threads 25 > .taskmaster/tasks/t16-summaries-run.json
```

## What it produces

- `summary`: deterministic bullet summary based on the last N messages (default 50)
- `key_facts`: extracted entities from those messages (URLs/emails/phone-like strings/amount-like strings)

## Notes / next

- This v1 is intentionally deterministic and has no LLM dependency.
- Next iteration can replace `summarize()` with an LLM-backed summarizer while keeping the same DB contract.
- We can also make it incremental (based on last summarized timestamp) by adding a `last_summarized_ts` column or storing a checkpoint in metadata.
