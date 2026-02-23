#!/usr/bin/env python3
"""Deterministic LessWrong raw fetcher (posts + comments).

- Pulls public data from LessWrong GraphQL endpoint.
- Writes normalized JSONL snapshots with provenance metadata.
- Maintains incremental cursors and checksum-based dedup.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import requests

DEFAULT_BASE = Path("/home/ubuntu/.openclaw/workspace/data/lesswrong")
STATE_FILE = "state.json"
UA = "HermesLessWrongFetcher/1.0 (+https://www.lesswrong.com)"
GRAPHQL_URL = "https://www.lesswrong.com/graphql"
REQUEST_DELAY_SECONDS = 3.0

POSTS_QUERY = """
query($limit:Int!, $offset:Int!) {
  posts(input:{terms:{view:"new", limit:$limit, offset:$offset}}) {
    results {
      _id
      title
      slug
      pageUrl
      url
      postedAt
      user { username slug }
      tags { name slug }
      canonicalSource
      canonicalSequenceId
      metaDate
      htmlBody
    }
  }
}
"""

COMMENTS_QUERY = """
query($limit:Int!, $offset:Int!) {
  comments(input:{terms:{view:"new", limit:$limit, offset:$offset}}) {
    results {
      _id
      postId
      postedAt
      pageUrl
      htmlBody
      user { username slug }
      post { _id slug pageUrl title }
    }
  }
}
"""


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def normalize_ts(ts: Optional[str]) -> str:
    if not ts:
        return "1970-01-01T00:00:00.000Z"
    return ts


def ts_key_and_id(item: Dict[str, Any]) -> Tuple[str, str]:
    return (normalize_ts(item.get("postedAt")), str(item.get("_id", "")))


def stable_hash(payload: Dict[str, Any]) -> str:
    s = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def ensure_dirs(base: Path) -> None:
    (base / "raw").mkdir(parents=True, exist_ok=True)


def load_json(path: Path, default: Dict[str, Any]) -> Dict[str, Any]:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def fetch_page(session: requests.Session, query: str, limit: int, offset: int) -> List[Dict[str, Any]]:
    r = session.post(
        GRAPHQL_URL,
        json={"query": query, "variables": {"limit": limit, "offset": offset}},
        timeout=30,
    )
    r.raise_for_status()
    payload = r.json()
    if "errors" in payload:
        raise RuntimeError(f"graphql_errors={payload['errors']}")
    key = "posts" if "posts" in payload.get("data", {}) else "comments"
    return payload["data"][key]["results"]


def iter_new_items(
    session: requests.Session,
    kind: str,
    query: str,
    cursor: Dict[str, str],
    page_size: int,
    max_pages: int,
) -> Iterable[Dict[str, Any]]:
    offset = 0
    pages = 0
    cursor_key = (cursor.get("postedAt", "1970-01-01T00:00:00.000Z"), cursor.get("id", ""))
    while pages < max_pages:
        batch = fetch_page(session, query, page_size, offset)
        if not batch:
            break
        stop = False
        for item in batch:
            key = ts_key_and_id(item)
            # Stream is newest-first; stop once we hit already-seen cursor boundary.
            if key <= cursor_key:
                stop = True
                break
            yield item
        pages += 1
        if stop or len(batch) < page_size:
            break
        offset += page_size
        time.sleep(REQUEST_DELAY_SECONDS)


def normalize_post(item: Dict[str, Any], fetched_at: str) -> Dict[str, Any]:
    source_url = item.get("pageUrl") or f"https://www.lesswrong.com/posts/{item.get('slug','')}"
    core = {
        "kind": "post",
        "id": item.get("_id"),
        "postedAt": item.get("postedAt"),
        "title": item.get("title"),
        "slug": item.get("slug"),
        "pageUrl": item.get("pageUrl"),
        "url": item.get("url"),
        "author": item.get("user") or {},
        "tags": item.get("tags") or [],
        "canonicalSource": item.get("canonicalSource"),
        "canonicalSequenceId": item.get("canonicalSequenceId"),
        "metaDate": item.get("metaDate"),
        "htmlBody": item.get("htmlBody"),
    }
    checksum = stable_hash(core)
    return {
        "schemaVersion": 1,
        "source": "lesswrong",
        "sourceType": "graphql",
        "endpoint": GRAPHQL_URL,
        "recordType": "post",
        "fetchedAt": fetched_at,
        "sourceUrl": source_url,
        "checksum": checksum,
        "data": core,
    }


def normalize_comment(item: Dict[str, Any], fetched_at: str) -> Dict[str, Any]:
    post = item.get("post") or {}
    source_url = item.get("pageUrl") or post.get("pageUrl") or f"https://www.lesswrong.com/posts/{post.get('slug','')}"
    core = {
        "kind": "comment",
        "id": item.get("_id"),
        "postId": item.get("postId"),
        "post": {
            "id": post.get("_id"),
            "slug": post.get("slug"),
            "title": post.get("title"),
            "pageUrl": post.get("pageUrl"),
        },
        "postedAt": item.get("postedAt"),
        "pageUrl": item.get("pageUrl"),
        "author": item.get("user") or {},
        "htmlBody": item.get("htmlBody"),
    }
    checksum = stable_hash(core)
    return {
        "schemaVersion": 1,
        "source": "lesswrong",
        "sourceType": "graphql",
        "endpoint": GRAPHQL_URL,
        "recordType": "comment",
        "fetchedAt": fetched_at,
        "sourceUrl": source_url,
        "checksum": checksum,
        "data": core,
    }


def load_seen_checksums(path: Path) -> set[str]:
    seen: set[str] = set()
    if not path.exists():
        return seen
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
                c = rec.get("checksum")
                if c:
                    seen.add(c)
            except json.JSONDecodeError:
                continue
    return seen


def append_jsonl(path: Path, rows: List[Dict[str, Any]]) -> int:
    if not rows:
        return 0
    with path.open("a", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    return len(rows)


def max_key(records: List[Dict[str, Any]], current: Dict[str, str]) -> Dict[str, str]:
    best = (current.get("postedAt", "1970-01-01T00:00:00.000Z"), current.get("id", ""))
    for rec in records:
        dat = rec.get("data") or {}
        key = (normalize_ts(dat.get("postedAt")), str(dat.get("id", "")))
        if key > best:
            best = key
    return {"postedAt": best[0], "id": best[1]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-dir", default=str(DEFAULT_BASE))
    ap.add_argument("--page-size", type=int, default=50)
    ap.add_argument("--max-pages", type=int, default=5)
    args = ap.parse_args()

    base = Path(args.base_dir)
    ensure_dirs(base)
    state_path = base / STATE_FILE
    posts_path = base / "raw" / "posts.jsonl"
    comments_path = base / "raw" / "comments.jsonl"

    state = load_json(
        state_path,
        {
            "schemaVersion": 1,
            "updatedAt": None,
            "cursors": {
                "posts": {"postedAt": "1970-01-01T00:00:00.000Z", "id": ""},
                "comments": {"postedAt": "1970-01-01T00:00:00.000Z", "id": ""},
            },
        },
    )

    session = requests.Session()
    session.headers.update({"User-Agent": UA, "Content-Type": "application/json"})

    fetched_at = utc_now_iso()

    raw_posts = list(
        iter_new_items(
            session,
            "posts",
            POSTS_QUERY,
            state["cursors"]["posts"],
            page_size=args.page_size,
            max_pages=args.max_pages,
        )
    )
    time.sleep(REQUEST_DELAY_SECONDS)
    raw_comments = list(
        iter_new_items(
            session,
            "comments",
            COMMENTS_QUERY,
            state["cursors"]["comments"],
            page_size=args.page_size,
            max_pages=args.max_pages,
        )
    )

    posts_rows = [normalize_post(x, fetched_at) for x in raw_posts]
    comments_rows = [normalize_comment(x, fetched_at) for x in raw_comments]

    seen_posts = load_seen_checksums(posts_path)
    seen_comments = load_seen_checksums(comments_path)
    new_posts = [r for r in posts_rows if r["checksum"] not in seen_posts]
    new_comments = [r for r in comments_rows if r["checksum"] not in seen_comments]

    wrote_posts = append_jsonl(posts_path, new_posts)
    wrote_comments = append_jsonl(comments_path, new_comments)

    if raw_posts:
        state["cursors"]["posts"] = max_key(posts_rows, state["cursors"]["posts"])
    if raw_comments:
        state["cursors"]["comments"] = max_key(comments_rows, state["cursors"]["comments"])
    state["updatedAt"] = utc_now_iso()
    state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    summary = {
        "fetchedPosts": len(raw_posts),
        "fetchedComments": len(raw_comments),
        "wrotePosts": wrote_posts,
        "wroteComments": wrote_comments,
        "cursorPosts": state["cursors"]["posts"],
        "cursorComments": state["cursors"]["comments"],
        "baseDir": str(base),
    }
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
