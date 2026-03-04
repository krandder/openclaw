#!/usr/bin/env python3
"""Ingest token usage from OpenClaw session JSONL files into SQLite.

Scans all agent session transcript files, extracts per-message usage
(input, output, cache_read, cache_write, cost), and inserts into
data/usage/usage.db.

Bookmark-based: tracks last-read byte offset per file to avoid re-processing.

Run by cron every 5 min or manually:
    python3 scripts/usage_ingest.py           # incremental
    python3 scripts/usage_ingest.py --rebuild  # full rebuild from scratch
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
from pathlib import Path

OPENCLAW_HOME = Path(os.environ.get("OPENCLAW_HOME", f"{os.environ['HOME']}/.openclaw"))
WORKSPACE = Path(os.environ.get("OPENCLAW_STATE_DIR", OPENCLAW_HOME / "workspace"))
AGENTS_DIR = OPENCLAW_HOME / "agents"
USAGE_DIR = WORKSPACE / "data" / "usage"
DB_PATH = USAGE_DIR / "usage.db"
BOOKMARKS_PATH = USAGE_DIR / ".ingest_bookmarks.json"

# Regex to extract task ID from the first user message (e.g. "# Task T636:" or "Task T510")
TASK_ID_RE = re.compile(r"(?:^|\s)(?:[#*]*\s*)?Task\s+T(\d+)", re.IGNORECASE)


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS usage (
            id TEXT PRIMARY KEY,
            timestamp TEXT NOT NULL,
            agent TEXT NOT NULL,
            session_id TEXT NOT NULL,
            task_id TEXT,
            model TEXT,
            provider TEXT,
            input_tokens INTEGER DEFAULT 0,
            output_tokens INTEGER DEFAULT 0,
            cache_read INTEGER DEFAULT 0,
            cache_write INTEGER DEFAULT 0,
            cost_total REAL DEFAULT 0
        )
    """)
    for idx, col in [
        ("idx_usage_timestamp", "timestamp"),
        ("idx_usage_agent", "agent"),
        ("idx_usage_session_id", "session_id"),
        ("idx_usage_task_id", "task_id"),
        ("idx_usage_model", "model"),
    ]:
        conn.execute(f"CREATE INDEX IF NOT EXISTS {idx} ON usage ({col})")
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


def extract_task_id_from_content(content: object) -> str | None:
    """Extract task ID from message content (text or content blocks)."""
    text = ""
    if isinstance(content, str):
        text = content
    elif isinstance(content, list):
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                text = block.get("text", "")
                break
    if not text:
        return None
    m = TASK_ID_RE.search(text[:500])  # only check start of message
    return m.group(1) if m else None


def ingest_file(
    conn: sqlite3.Connection,
    filepath: Path,
    offset: int,
    agent: str,
) -> int:
    """Ingest usage records from a session JSONL file. Returns new byte offset."""
    try:
        size = filepath.stat().st_size
    except (OSError, PermissionError):
        return offset
    if size <= offset:
        return offset

    # Derive session_id from filename (UUID.jsonl)
    session_id = filepath.stem

    # Track state as we parse through the file
    current_model: str | None = None
    current_provider: str | None = None
    task_id: str | None = None
    found_task_id = offset > 0  # if resuming, we already missed the first message
    inserted = 0

    try:
        with open(filepath) as f:
            # If resuming mid-file, we may miss model_change events from earlier.
            # For incremental runs this is acceptable — the model field may be null
            # for some records. A --rebuild will capture everything correctly.
            f.seek(offset)
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue

                rec_type = rec.get("type")

                # Track model changes
                if rec_type == "model_change":
                    current_model = rec.get("modelId")
                    current_provider = rec.get("provider")
                    continue

                if rec_type != "message":
                    continue

                msg = rec.get("message", {})

                # Extract task_id from the first user message (task prompt)
                if not found_task_id and msg.get("role") == "user":
                    task_id = extract_task_id_from_content(msg.get("content"))
                    found_task_id = True

                # Only insert usage from assistant messages
                if msg.get("role") != "assistant":
                    continue
                usage = msg.get("usage")
                if not usage:
                    continue

                msg_id = rec.get("id")
                timestamp = rec.get("timestamp")
                if not msg_id or not timestamp:
                    continue

                # Extract cost
                cost = usage.get("cost", 0)
                if isinstance(cost, dict):
                    cost = cost.get("total", 0) or 0

                try:
                    conn.execute(
                        """INSERT OR IGNORE INTO usage
                           (id, timestamp, agent, session_id, task_id, model, provider,
                            input_tokens, output_tokens, cache_read, cache_write, cost_total)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (
                            msg_id,
                            timestamp,
                            agent,
                            session_id,
                            task_id,
                            current_model,
                            current_provider,
                            usage.get("input", 0) or 0,
                            usage.get("output", 0) or 0,
                            usage.get("cacheRead", 0) or 0,
                            usage.get("cacheWrite", 0) or 0,
                            cost,
                        ),
                    )
                    inserted += 1
                except sqlite3.Error:
                    continue

    except PermissionError:
        return offset

    new_offset = filepath.stat().st_size
    if inserted > 0:
        conn.commit()
    return new_offset


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest session usage into SQLite")
    parser.add_argument("--rebuild", action="store_true", help="Drop and rebuild from scratch")
    args = parser.parse_args()

    USAGE_DIR.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(DB_PATH))
    try:
        if args.rebuild:
            conn.execute("DROP TABLE IF EXISTS usage")
            conn.commit()
            bookmarks: dict[str, int] = {}
        else:
            bookmarks = load_bookmarks()

        init_db(conn)

        updated = False

        # Scan all agent session directories
        if not AGENTS_DIR.is_dir():
            return

        for agent_dir in sorted(AGENTS_DIR.iterdir()):
            if not agent_dir.is_dir():
                continue
            agent = agent_dir.name
            if agent.startswith("."):
                continue
            sessions_dir = agent_dir / "sessions"
            if not sessions_dir.is_dir():
                continue

            for jsonl in sorted(sessions_dir.glob("*.jsonl")):
                fkey = str(jsonl)
                old_offset = bookmarks.get(fkey, 0)
                new_offset = ingest_file(conn, jsonl, old_offset, agent)
                if new_offset != old_offset:
                    bookmarks[fkey] = new_offset
                    updated = True

        # Also scan session archive if it exists
        archive_dir = AGENTS_DIR / ".session-archive"
        if archive_dir.is_dir():
            for jsonl in sorted(archive_dir.glob("*.jsonl")):
                # Try to extract agent from filename pattern: {agent}_{uuid}.jsonl
                fname = jsonl.stem
                parts = fname.split("_", 1)
                agent = parts[0] if len(parts) == 2 else "unknown"

                fkey = str(jsonl)
                old_offset = bookmarks.get(fkey, 0)
                new_offset = ingest_file(conn, jsonl, old_offset, agent)
                if new_offset != old_offset:
                    bookmarks[fkey] = new_offset
                    updated = True

        if updated:
            save_bookmarks(bookmarks)

    finally:
        conn.close()


if __name__ == "__main__":
    main()
