#!/usr/bin/env python3
"""Build search-ready LessWrong corpus artifacts from raw snapshots.

Inputs:
  data/lesswrong/raw/posts.jsonl
  data/lesswrong/raw/comments.jsonl

Outputs (under data/lesswrong/index):
  corpus.jsonl        chunked documents with stable chunk_id
  by_id.json          doc/chunk lookup metadata
  tokens.json         normalized token -> chunk ids index
  manifest.json       deterministic content hashes and counts
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")
WORD_RE = re.compile(r"[a-z0-9_]{2,}")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def normalize_text(s: str) -> str:
    s = html.unescape(s or "")
    s = TAG_RE.sub(" ", s)
    s = WS_RE.sub(" ", s).strip()
    return s


def iter_raw(path: Path) -> Iterable[dict]:
    if not path.exists():
        return
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            yield json.loads(line)


def chunk_words(text: str, size: int, overlap: int) -> List[str]:
    words = text.split()
    if not words:
        return []
    chunks: List[str] = []
    step = max(1, size - overlap)
    for i in range(0, len(words), step):
        part = words[i : i + size]
        if not part:
            break
        chunks.append(" ".join(part))
        if i + size >= len(words):
            break
    return chunks


def doc_from_record(record: dict, kind: str) -> dict:
    data = record.get("data", {})
    rid = data.get("id") or record.get("checksum")
    author = (data.get("author") or {}).get("username")
    title = data.get("title") if kind == "post" else None
    post = data.get("post") or {}
    post_id = data.get("postId") or post.get("id")
    post_title = post.get("title")
    raw_text = data.get("htmlBody") or ""
    text = normalize_text(raw_text)
    canonical = {
        "source": "lesswrong",
        "kind": kind,
        "id": rid,
        "title": title,
        "postId": post_id,
        "postTitle": post_title,
        "author": author,
        "postedAt": data.get("postedAt"),
        "pageUrl": data.get("pageUrl"),
        "slug": data.get("slug"),
        "text": text,
    }
    canonical["doc_id"] = f"lw:{kind}:{rid}"
    canonical["doc_hash"] = sha256_text(json.dumps(canonical, sort_keys=True, ensure_ascii=False))
    return canonical


def build_index(raw_dir: Path, out_dir: Path, chunk_size: int, chunk_overlap: int) -> dict:
    docs: List[dict] = []
    for rec in iter_raw(raw_dir / "posts.jsonl") or []:
        docs.append(doc_from_record(rec, "post"))
    for rec in iter_raw(raw_dir / "comments.jsonl") or []:
        docs.append(doc_from_record(rec, "comment"))

    docs.sort(key=lambda d: (d.get("postedAt") or "", d["doc_id"]))

    corpus_rows: List[dict] = []
    by_id: Dict[str, dict] = {}
    token_map: Dict[str, set] = {}

    for doc in docs:
        chunks = chunk_words(doc.get("text", ""), chunk_size, chunk_overlap)
        if not chunks:
            continue
        by_id[doc["doc_id"]] = {
            "kind": doc["kind"],
            "title": doc.get("title"),
            "postId": doc.get("postId"),
            "postTitle": doc.get("postTitle"),
            "author": doc.get("author"),
            "postedAt": doc.get("postedAt"),
            "pageUrl": doc.get("pageUrl"),
            "doc_hash": doc.get("doc_hash"),
            "chunks": len(chunks),
        }
        for idx, chunk_text in enumerate(chunks):
            chunk_id = f"{doc['doc_id']}#c{idx:04d}"
            row = {
                "chunk_id": chunk_id,
                "doc_id": doc["doc_id"],
                "chunk_index": idx,
                "text": chunk_text,
                "hash": sha256_text(chunk_text),
                "kind": doc["kind"],
                "title": doc.get("title") or doc.get("postTitle"),
                "author": doc.get("author"),
                "postedAt": doc.get("postedAt"),
                "pageUrl": doc.get("pageUrl"),
            }
            corpus_rows.append(row)
            for tok in set(WORD_RE.findall(chunk_text.lower())):
                token_map.setdefault(tok, set()).add(chunk_id)

    corpus_rows.sort(key=lambda r: r["chunk_id"])

    out_dir.mkdir(parents=True, exist_ok=True)

    corpus_path = out_dir / "corpus.jsonl"
    with corpus_path.open("w", encoding="utf-8") as fh:
        for row in corpus_rows:
            fh.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")

    by_id_path = out_dir / "by_id.json"
    by_id_json = json.dumps(dict(sorted(by_id.items())), ensure_ascii=False, sort_keys=True, indent=2)
    by_id_path.write_text(by_id_json + "\n", encoding="utf-8")

    tokens_path = out_dir / "tokens.json"
    tokens_obj = {k: sorted(v) for k, v in sorted(token_map.items())}
    tokens_json = json.dumps(tokens_obj, ensure_ascii=False, sort_keys=True)
    tokens_path.write_text(tokens_json + "\n", encoding="utf-8")

    manifest = {
        "source": "lesswrong",
        "schemaVersion": 1,
        "chunkSize": chunk_size,
        "chunkOverlap": chunk_overlap,
        "documents": len(by_id),
        "chunks": len(corpus_rows),
        "hashes": {
            "corpus": sha256_text(corpus_path.read_text(encoding="utf-8")),
            "by_id": sha256_text(by_id_json),
            "tokens": sha256_text(tokens_json),
        },
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw-dir", default="/home/ubuntu/.openclaw/workspace/data/lesswrong/raw")
    ap.add_argument("--out-dir", default="/home/ubuntu/.openclaw/workspace/data/lesswrong/index")
    ap.add_argument("--chunk-size", type=int, default=220)
    ap.add_argument("--chunk-overlap", type=int, default=40)
    args = ap.parse_args()

    manifest = build_index(Path(args.raw_dir), Path(args.out_dir), args.chunk_size, args.chunk_overlap)
    print(json.dumps(manifest, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
