#!/usr/bin/env python3
"""5why_export_incidents.py

Exports incidents from 5WHY.md into workspace/data so they can be indexed by ChromaDB
(via scripts/sync_chromadb.py which ingests workspace/data/**/*.md).

Outputs:
- data/5why/incidents_index.json            (metadata)
- data/5why/incidents.md                    (chunked markdown; good for semantic search)
- data/5why/incident_chunks.jsonl           (one json per chunk)

Chunking policy:
- Split each incident into ~1200-1800 char chunks at blank lines.
- Preserve incident id + title in each chunk header.

Usage:
  python3 scripts/5why_export_incidents.py [path/to/5WHY.md]
"""

from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

INCIDENT_RE = re.compile(r"^## Incident (?P<id>\d{4}-\d{2}-\d{2}-\d{2}):(?P<title>.*)$", re.M)


@dataclass
class Incident:
    incident_id: str
    title: str
    md: str


def slice_incidents(md: str) -> list[Incident]:
    matches = list(INCIDENT_RE.finditer(md))
    out: list[Incident] = []
    for i, m in enumerate(matches):
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(md)
        inc_md = md[start:end].strip() + "\n"
        out.append(Incident(m.group("id"), m.group("title").strip(), inc_md))
    return out


def chunk_markdown(text: str, min_chars: int = 900, max_chars: int = 1600) -> list[str]:
    """Chunk by paragraphs while trying to keep chunks within [min_chars,max_chars]."""
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[str] = []
    cur: list[str] = []
    cur_len = 0

    def flush():
        nonlocal cur, cur_len
        if cur:
            chunks.append("\n\n".join(cur).strip() + "\n")
            cur, cur_len = [], 0

    for p in paras:
        if not cur:
            cur = [p]
            cur_len = len(p)
            continue

        # If adding would exceed max, flush first.
        if cur_len + 2 + len(p) > max_chars and cur_len >= min_chars:
            flush()
            cur = [p]
            cur_len = len(p)
        else:
            cur.append(p)
            cur_len += 2 + len(p)

    flush()
    return chunks


def main(argv: list[str]) -> int:
    src = Path(argv[1]) if len(argv) > 1 else Path("5WHY.md")
    if not src.exists():
        print(f"ERROR: missing {src}")
        return 2

    md = src.read_text(encoding="utf-8")
    incidents = slice_incidents(md)

    data_dir = Path(os.path.expanduser("~/.openclaw/workspace/data/5why"))
    data_dir.mkdir(parents=True, exist_ok=True)

    index = []
    chunks_jsonl: list[dict] = []

    out_md_lines: list[str] = []
    out_md_lines.append("# 5WHY Incidents (export)\n")
    out_md_lines.append("> Auto-generated from /home/ubuntu/.openclaw/workspace/5WHY.md.\n")

    for inc in incidents:
        inc_chunks = chunk_markdown(inc.md)
        index.append(
            {
                "incidentId": inc.incident_id,
                "title": inc.title,
                "chunkCount": len(inc_chunks),
            }
        )
        out_md_lines.append(f"\n---\n\n## Incident {inc.incident_id}: {inc.title}\n")
        for j, ch in enumerate(inc_chunks, start=1):
            out_md_lines.append(f"\n### Chunk {j}/{len(inc_chunks)}\n")
            out_md_lines.append(ch)
            chunks_jsonl.append(
                {
                    "incidentId": inc.incident_id,
                    "title": inc.title,
                    "chunk": j,
                    "chunkCount": len(inc_chunks),
                    "text": ch,
                }
            )

    (data_dir / "incidents_index.json").write_text(
        json.dumps({"source": str(src), "incidents": index}, indent=2), encoding="utf-8"
    )
    (data_dir / "incidents.md").write_text("\n".join(out_md_lines).rstrip() + "\n", encoding="utf-8")

    jsonl_path = data_dir / "incident_chunks.jsonl"
    with jsonl_path.open("w", encoding="utf-8") as f:
        for obj in chunks_jsonl:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")

    print(f"exported_incidents={len(incidents)}")
    print(f"out_dir={data_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
