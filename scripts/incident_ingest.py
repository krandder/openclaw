#!/usr/bin/env python3
"""Ingest incident JSONL files into SQLite for dashboard queries.

Reads all data/incidents/*.jsonl files, inserts new lines into incidents.db.
Bookmark-based: tracks last-read offset per file, only ingests new lines.

Run by watchdog every 2min or manually:
    python3 scripts/incident_ingest.py
"""
from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

WORKSPACE = Path(os.environ.get("OPENCLAW_STATE_DIR", f"{os.environ['HOME']}/.openclaw/workspace"))
INCIDENTS_DIR = WORKSPACE / "data" / "incidents"
DB_PATH = INCIDENTS_DIR / "incidents.db"
BOOKMARKS_PATH = INCIDENTS_DIR / ".ingest_bookmarks.json"


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS incidents (
            id TEXT PRIMARY KEY,
            ts TEXT NOT NULL,
            severity TEXT NOT NULL,
            category TEXT NOT NULL,
            source TEXT,
            detection TEXT,
            summary TEXT NOT NULL,
            detail TEXT,
            context TEXT,
            chain_id TEXT,
            parent_id TEXT,
            tags TEXT,
            resolved INTEGER DEFAULT 0,
            resolved_at TEXT,
            resolved_by TEXT
        )
    """)
    # Create indexes for common query patterns
    for idx, col in [
        ("idx_incidents_ts", "ts"),
        ("idx_incidents_severity", "severity"),
        ("idx_incidents_category", "category"),
        ("idx_incidents_chain_id", "chain_id"),
        ("idx_incidents_resolved", "resolved"),
    ]:
        conn.execute(f"CREATE INDEX IF NOT EXISTS {idx} ON incidents ({col})")
    conn.commit()


def load_bookmarks() -> dict[str, int]:
    if BOOKMARKS_PATH.exists():
        try:
            return json.loads(BOOKMARKS_PATH.read_text())
        except Exception:
            pass
    return {}


def save_bookmarks(bookmarks: dict[str, int]) -> None:
    BOOKMARKS_PATH.write_text(json.dumps(bookmarks, indent=2) + "\n")


def ingest_file(conn: sqlite3.Connection, filepath: Path, offset: int) -> int:
    """Ingest new lines from a JSONL file starting at offset. Returns new offset."""
    size = filepath.stat().st_size
    if size <= offset:
        return offset

    inserted = 0
    with open(filepath, "r") as f:
        f.seek(offset)
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue

            try:
                conn.execute(
                    """INSERT OR IGNORE INTO incidents
                       (id, ts, severity, category, source, detection, summary, detail,
                        context, chain_id, parent_id, tags, resolved, resolved_at, resolved_by)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        rec.get("id"),
                        rec.get("ts"),
                        rec.get("severity"),
                        rec.get("category"),
                        rec.get("source"),
                        rec.get("detection"),
                        rec.get("summary"),
                        rec.get("detail"),
                        json.dumps(rec.get("context")) if rec.get("context") else None,
                        rec.get("chain_id"),
                        rec.get("parent_id"),
                        json.dumps(rec.get("tags")) if rec.get("tags") else None,
                        1 if rec.get("resolved") else 0,
                        rec.get("resolved_at"),
                        rec.get("resolved_by"),
                    ),
                )
                inserted += 1
            except sqlite3.Error:
                continue

    new_offset = filepath.stat().st_size
    if inserted > 0:
        conn.commit()
    return new_offset


def main() -> None:
    INCIDENTS_DIR.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(DB_PATH))
    try:
        init_db(conn)
        bookmarks = load_bookmarks()
        updated = False

        for jsonl in sorted(INCIDENTS_DIR.glob("*.jsonl")):
            fname = jsonl.name
            old_offset = bookmarks.get(fname, 0)
            new_offset = ingest_file(conn, jsonl, old_offset)
            if new_offset != old_offset:
                bookmarks[fname] = new_offset
                updated = True

        if updated:
            save_bookmarks(bookmarks)

    finally:
        conn.close()


if __name__ == "__main__":
    main()
