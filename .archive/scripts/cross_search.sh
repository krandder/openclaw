#!/usr/bin/env bash
set -euo pipefail

QUERY="${1:-}"
if [[ -z "$QUERY" ]]; then
  echo "Usage: $0 \"query\""
  exit 1
fi

echo "== QMD =="
/home/ubuntu/.bun/bin/qmd query "$QUERY" --json -n 8 || true

echo "\n== ChromaDB (knowledge_base) =="
/home/ubuntu/.openclaw/workspace/.venv_memory/bin/python - <<'PY'
import os, json
from chromadb import PersistentClient
q = os.environ.get('QUERY')
client = PersistentClient(path=os.path.expanduser('~/.jarvis/memoria'))
for cname in ['knowledge_base','health_laudos']:
    try:
        col = client.get_collection(cname)
    except Exception:
        continue
    r = col.query(query_texts=[q], n_results=5)
    print(f"[{cname}]")
    docs = r.get('documents',[[]])[0]
    metas = r.get('metadatas',[[]])[0]
    dists = r.get('distances',[[]])[0]
    for i,(d,m,dist) in enumerate(zip(docs, metas, dists), start=1):
        path = (m or {}).get('path','?')
        snippet = (d or '').replace('\n',' ')[:220]
        print(f"{i}. dist={dist:.4f} path={path} :: {snippet}")
PY
