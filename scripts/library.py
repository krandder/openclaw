#!/usr/bin/env python3
"""Book query & storage system for OpenClaw.

Search Library Genesis, download books, and maintain a searchable local catalog
with FTS5 full-text search. Designed for agent and human use.

Usage:
    library search "distributed systems" [--type title|author] [--format pdf] [--save] [--json]
    library download <md5> [--enrich]
    library list [query] [--downloaded] [--format ext] [--json]
    library info <md5> [--json]
    library export [--format json|csv]
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import re
import sqlite3
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[1]
DATA_DIR = WORKSPACE / "data" / "library"
BOOKS_DIR = DATA_DIR / "books"
DB_PATH = DATA_DIR / "catalog.db"
EXTRACTIONS_DIR = DATA_DIR / "extractions"
ATOMS_PATH = DATA_DIR / "atoms.yaml"
LIBRARY_MIND_PATH = DATA_DIR / "library_mind.md"
REFERENCE_DIR = DATA_DIR / "reference"

# Rate limiting
_last_request_time = 0.0
RATE_LIMIT_SECONDS = 2.0


# ---------------------------------------------------------------------------
# Rate limiter
# ---------------------------------------------------------------------------

def _rate_limit():
    """Enforce minimum delay between outbound HTTP requests."""
    global _last_request_time
    now = time.time()
    elapsed = now - _last_request_time
    if elapsed < RATE_LIMIT_SECONDS:
        time.sleep(RATE_LIMIT_SECONDS - elapsed)
    _last_request_time = time.time()


# ---------------------------------------------------------------------------
# Database layer
# ---------------------------------------------------------------------------

def get_db() -> sqlite3.Connection:
    """Open (and optionally initialize) the catalog database."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(DB_PATH))
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    init_db(db)
    return db


def init_db(db: sqlite3.Connection) -> None:
    """Create tables and triggers if they don't exist."""
    db.executescript("""
        CREATE TABLE IF NOT EXISTS books (
            md5         TEXT PRIMARY KEY,
            libgen_id   TEXT,
            title       TEXT NOT NULL,
            author      TEXT,
            publisher   TEXT,
            year        TEXT,
            language    TEXT,
            pages       TEXT,
            extension   TEXT,
            size_bytes  INTEGER,
            isbn        TEXT,
            subjects    TEXT,
            ol_key      TEXT,
            description TEXT,
            filepath    TEXT,
            downloaded  INTEGER DEFAULT 0,
            added_at    TEXT DEFAULT (datetime('now')),
            updated_at  TEXT DEFAULT (datetime('now'))
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS books_fts USING fts5(
            title, author, subjects, description,
            content='books', content_rowid='rowid'
        );

        -- Sync triggers
        CREATE TRIGGER IF NOT EXISTS books_ai AFTER INSERT ON books BEGIN
            INSERT INTO books_fts(rowid, title, author, subjects, description)
            VALUES (new.rowid, new.title, new.author, new.subjects, new.description);
        END;

        CREATE TRIGGER IF NOT EXISTS books_ad AFTER DELETE ON books BEGIN
            INSERT INTO books_fts(books_fts, rowid, title, author, subjects, description)
            VALUES ('delete', old.rowid, old.title, old.author, old.subjects, old.description);
        END;

        CREATE TRIGGER IF NOT EXISTS books_au AFTER UPDATE ON books BEGIN
            INSERT INTO books_fts(books_fts, rowid, title, author, subjects, description)
            VALUES ('delete', old.rowid, old.title, old.author, old.subjects, old.description);
            INSERT INTO books_fts(rowid, title, author, subjects, description)
            VALUES (new.rowid, new.title, new.author, new.subjects, new.description);
        END;
    """)


def upsert_book(db: sqlite3.Connection, book: dict) -> None:
    """Insert or update a book record."""
    cols = [
        "md5", "libgen_id", "title", "author", "publisher", "year",
        "language", "pages", "extension", "size_bytes", "isbn", "subjects",
        "ol_key", "description", "filepath", "downloaded",
    ]
    present = {k: v for k, v in book.items() if k in cols and v is not None}
    md5 = present.get("md5")

    # Check if row exists already
    existing = db.execute("SELECT 1 FROM books WHERE md5 = ?", [md5]).fetchone() if md5 else None

    if existing:
        # Pure UPDATE — skip md5 from SET clause
        updates = {k: v for k, v in present.items() if k != "md5"}
        if not updates:
            return
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        sql = f"UPDATE books SET {set_clause}, updated_at = datetime('now') WHERE md5 = ?"
        db.execute(sql, list(updates.values()) + [md5])
    else:
        # INSERT with ON CONFLICT fallback
        placeholders = ", ".join(f"{k} = excluded.{k}" for k in present if k != "md5")
        sql = (
            f"INSERT INTO books ({', '.join(present.keys())}) "
            f"VALUES ({', '.join('?' for _ in present)}) "
            f"ON CONFLICT(md5) DO UPDATE SET {placeholders}, updated_at = datetime('now')"
        )
        db.execute(sql, list(present.values()))
    db.commit()


def list_books(db: sqlite3.Connection, query: str | None = None,
               downloaded_only: bool = False, ext: str | None = None) -> list[dict]:
    """Query the local catalog, optionally using FTS5."""
    if query:
        # FTS5 query — quote terms for safety
        fts_query = " ".join(f'"{w}"' for w in query.split())
        sql = """
            SELECT b.* FROM books b
            JOIN books_fts f ON b.rowid = f.rowid
            WHERE books_fts MATCH ?
        """
        params: list = [fts_query]
    else:
        sql = "SELECT * FROM books"
        params = []

    conditions = []
    if downloaded_only:
        conditions.append("b.downloaded = 1" if query else "downloaded = 1")
    if ext:
        conditions.append(f"{'b.' if query else ''}extension = ?")
        params.append(ext)

    if conditions:
        joiner = " AND " if " WHERE " in sql else " WHERE "
        sql += joiner + " AND ".join(conditions)

    sql += f" ORDER BY {'b.' if query else ''}added_at DESC"
    rows = db.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


def get_book(db: sqlite3.Connection, md5_prefix: str) -> dict | None:
    """Get a single book by full or partial MD5."""
    md5_prefix = md5_prefix.lower()
    if len(md5_prefix) == 32:
        row = db.execute("SELECT * FROM books WHERE md5 = ?", [md5_prefix]).fetchone()
    else:
        row = db.execute(
            "SELECT * FROM books WHERE md5 LIKE ? LIMIT 1",
            [md5_prefix + "%"]
        ).fetchone()
    return dict(row) if row else None


# ---------------------------------------------------------------------------
# Size parsing
# ---------------------------------------------------------------------------

def _parse_size(size_str: str) -> int | None:
    """Parse '1 MB', '884 kB' etc. to bytes."""
    m = re.match(r"([\d.]+)\s*(kb|mb|gb|bytes?)", size_str.strip(), re.IGNORECASE)
    if not m:
        return None
    val = float(m.group(1))
    unit = m.group(2).lower()
    multipliers = {"byte": 1, "bytes": 1, "kb": 1024, "mb": 1024**2, "gb": 1024**3}
    return int(val * multipliers.get(unit, 1))


# ---------------------------------------------------------------------------
# Research utilities
# ---------------------------------------------------------------------------

def _slugify(text: str) -> str:
    """Convert text to a slug for IDs and filenames."""
    text = text.lower().strip()
    text = re.sub(r'[^a-z0-9\s-]', '', text)
    text = re.sub(r'[\s-]+', '-', text)
    return text[:40].rstrip('-')


def _find_reference_notes(title: str) -> list[Path]:
    """Search reference repos for notes matching this book.

    Requires at least 2 keyword matches (or 1 if title has only 1 keyword)
    to avoid false positives like 'rethinking' matching 'thinking'.
    """
    if not REFERENCE_DIR.exists():
        return []
    stop = {"the", "a", "an", "of", "to", "in", "for", "and", "or", "is",
            "it", "how", "what", "why", "about", "from", "with", "your",
            "that", "this", "into", "been", "have", "will", "than", "them"}
    keywords = [w.lower() for w in re.split(r'\W+', title)
                if w.lower() not in stop and len(w) > 2]
    if not keywords:
        return []
    min_matches = min(2, len(keywords))
    matches = []
    for md_file in REFERENCE_DIR.rglob("*.md"):
        name = md_file.stem.lower().replace("-", " ").replace("_", " ")
        hit_count = sum(1 for kw in keywords if kw in name)
        if hit_count >= min_matches:
            matches.append(md_file)
    return sorted(matches)


def _load_existing_extraction(ext_dir: Path) -> dict[str, str]:
    """Load existing extraction files as raw text."""
    result = {}
    for name in ["book", "principles", "frameworks", "concepts", "connections", "passages"]:
        path = ext_dir / f"{name}.yaml"
        if path.exists():
            result[name] = path.read_text(encoding="utf-8")
    return result


def _get_other_books_summary(current_md5: str) -> str:
    """Get mind_cards from other extracted books for connection-finding."""
    if not EXTRACTIONS_DIR.exists():
        return "No other books extracted yet.\n"
    lines = []
    for d in sorted(EXTRACTIONS_DIR.iterdir()):
        if not d.is_dir() or d.name == current_md5:
            continue
        book_yaml = d / "book.yaml"
        if not book_yaml.exists():
            continue
        content = book_yaml.read_text(encoding="utf-8")
        title_m = re.search(r'title:\s*["\']?(.+?)["\']?\s*$', content, re.M)
        mind_m = re.search(r'mind_card:\s*>\s*\n((?:\s+.+\n)*)', content)
        title = title_m.group(1).strip() if title_m else d.name
        mind = mind_m.group(1).strip() if mind_m else "(no mind card yet)"
        principles_path = d / "principles.yaml"
        pid_matches = re.findall(
            r'id:\s*["\'](.+?)["\']',
            principles_path.read_text(encoding="utf-8") if principles_path.exists() else ""
        )
        pids = ", ".join(pid_matches[:8]) if pid_matches else "(no principles yet)"
        lines.append(
            f"**{title}** (md5: `{d.name}`)\n"
            f"  Principle IDs: {pids}\n"
            f"  Mind card: {mind}\n"
        )
    return "\n".join(lines) if lines else "No other books extracted yet.\n"


def _build_first_read_prompt(
    md5: str, title: str, author: str, year: str, date: str,
    book_slug: str, ext_dir: Path, md_path: Path | None,
    ref_notes: list[Path], atoms_text: str, other_books: str,
) -> str:
    """Build the self-contained prompt for a first analytical reading."""
    # Book text info
    if md_path and md_path.exists():
        md_lines = sum(1 for _ in open(md_path, encoding="utf-8"))
        md_bytes = md_path.stat().st_size
        book_line = f"`{md_path}` ({md_lines:,} lines, {md_bytes:,} bytes)"
    else:
        book_line = "NOT AVAILABLE — run `library convert` first"

    ref_section = ""
    if ref_notes:
        ref_section = "\n**Reference notes** (use to cross-check, but extract from primary source):\n"
        ref_section += "\n".join(f"- `{p}`" for p in ref_notes)

    return f"""# Deep Reading Session: {title}

Session #001 — First analytical read
Date: {date}

## Your Task

Conduct a deep analytical reading of **"{title}"** by {author} and produce
structured knowledge extractions. This is the **first reading** — produce
the complete base extraction.

Read the full book text. If reference notes are available, use them to
cross-check, but always extract from the primary source.

## Source Material

**Book text:** {book_line}
{ref_section}

## Output Files

Write each file to: `{ext_dir}/`
Use YAML format. Follow the templates below exactly.

---

### 1. `book.yaml` — Book Card

The top-level intelligence card. The `mind_card` is the single most important
field — it must be dense enough (~150 tokens max) to work when loaded
alongside 100+ other book cards as "library awareness" context.

```yaml
book:
  md5: "{md5}"
  title: "{title}"
  author: "{author}"
  year: {year}

  # One-paragraph thesis — the book's central argument
  thesis: >
    [A clear, standalone paragraph. Someone who reads only this
    should understand the book's core claim.]

  # What does this book uniquely contribute (not available elsewhere)?
  unique_contribution: >
    [What would be lost if this book didn't exist?]

  # Compressed card for "library mind" (~150 tokens MAX)
  # Gets concatenated with 100+ other cards. Every word must earn its place.
  # Format: Title (Author): [core insight in 3-5 dense sentences]
  mind_card: >
    [Title] ([Author]): [Dense summary. Core insight, key mechanism,
    practical implication. No filler.]

  # When should an agent reach for this book?
  # Write as experiential situation descriptions — what it FEELS like
  retrieval_cues:
    - "[Situation 1 — written from inside the experience]"
    - "[Situation 2]"
    - "[Situation 3]"
    - "[Situation 4]"

  domains:
    - [domain_1]
    - [domain_2]

  # Related books by STRUCTURAL similarity, not just topic
  related:
    - title: "[Book]"
      relationship: "[How they relate structurally]"
```

---

### 2. `principles.yaml` — Core Principles (5-15)

Each principle is a standalone unit of knowledge. Only genuinely distinct
insights — no padding, no chapter summaries. Each should pass: "Would I
still find this valuable in 5 years?"

```yaml
principles:
  - id: "{book_slug}-001"

    # Clear, standalone, quotable
    statement: >
      [A complete thought that makes sense without any other context.
      Not "the author argues X" but the insight itself as universal truth.]

    # Multi-level abstraction — encode at 4 levels
    abstraction:
      narrative: >
        [The specific story/example from the book]
      pattern: >
        [Abstract away the domain — what general pattern is this?]
      dynamic: "[~10 words — the underlying force]"
      archetype: "[~5 words — the universal shape]"

    # Conceptual atoms — weighted 0.0-1.0
    # Use atoms from the vocabulary below. 3-8 per principle.
    # Add new atoms ONLY if nothing in the vocabulary fits.
    atoms:
      [atom_name]: [weight]
      [atom_name]: [weight]

    # Principle type
    # One of: causal_mechanism, heuristic, framework, warning_sign,
    #   decision_rule, mental_model, counterintuitive_finding,
    #   design_principle, diagnostic_tool
    type: "[type]"

    # Supporting evidence from the book (2-4 items)
    evidence:
      - "[Specific case, data point, or example from the book]"

    # The felt experience of being in this situation
    # Write in second person, present tense. Experiential, not analytical.
    feels_like: >
      [You're in a meeting and... / Everything looks fine but... /
      You keep hearing advice to...]

    # When is this principle MORE applicable?
    amplified_by:
      - "[Condition that increases relevance]"

    # When is this principle LESS applicable?
    attenuated_by:
      - "[Condition that decreases relevance]"

    # What should you DO if this applies?
    action_implications:
      - "[Concrete action]"

    # Tags for filtering
    tags:
      situation_type: [tag1, tag2]
      emotional_tone: [tag1, tag2]
      decision_type: [tag1, tag2]
      time_horizon: [short_term | medium_term | long_term | structural]
      org_stage: [pre_product | early | growth | mature | dominant | declining]
```

---

### 3. `frameworks.yaml` — Frameworks & Mental Tools

Structured, procedural tools. More "how to think about X" than "X is true."

```yaml
frameworks:
  - id: "{book_slug}-fw-001"
    name: "[Framework name]"
    description: >
      [What this framework does and when to use it]
    steps:
      - "[Step 1]"
      - "[Step 2]"
    interpretation: >
      [How to read the results]
    applies_to: "[What situations this helps with]"
    source_chapter: [number or name]
```

---

### 4. `concepts.yaml` — Concept Definitions

Terms the book introduces or gives specific meaning to.

```yaml
concepts:
  - term: "[Term]"
    definition: >
      [Clear definition as the author uses it]
    contrast_with: "[What this is confused with, and how it differs]"
    common_misuse: >
      [How this term is commonly misapplied]"
```

---

### 5. `connections.yaml` — Cross-Book Connections

Links to other books in the library. Focus on STRUCTURAL connections
(shared dynamics, analogous mechanisms) not just topical overlap.

Relationship types: `causal_sequence`, `structural_analogy`,
`surprising_parallel`, `tension`, `complement`, `prerequisite`, `application_of`

**Other books in the library (look for connections to these):**

{other_books}

```yaml
connections:
  - from: "{book_slug}-001"
    to: "[other-book-principle-id]"
    relationship: "[relationship_type]"
    description: >
      [Why these connect. The best connections surprise — "I never thought
      of X and Y as related, but they share the same dynamic."]
```

---

### 6. `passages.yaml` — Memorable Passages

Specific quotes worth preserving verbatim. 3-8 per book, only the truly notable.

```yaml
passages:
  - text: >
      "[Exact quote]"
    chapter: [number or name]
    why_notable: "[What makes this stick]"
```

---

## Atom Vocabulary

Use these atoms for principle decomposition. Weight each 0.0-1.0.
Use 3-8 atoms per principle. Add new atoms ONLY if nothing fits.

If you add new atoms, append them to `{ATOMS_PATH}` using the same format.

```yaml
{atoms_text}
```

---

## Quality Standards

1. **Principles: 5-15 per book.** Each must be genuinely distinct.
   "The author emphasizes X" is NOT a principle.
   "X causes Y through mechanism Z, which means you should do W" IS.

2. **Mind card: ~150 tokens.** Dense enough that an agent scanning 100 cards
   can identify WHICH book to consult for a given problem.

3. **feels_like: write from inside.** Not "this applies when organizations
   face disruption" but "your best customers keep telling you the new thing
   is a toy. Your margins are healthy. Every spreadsheet says stay the course."

4. **Connections: surprising > obvious.** Two books on the same topic connecting
   is trivial. Two books on DIFFERENT topics sharing an underlying dynamic is insight.

5. **Atoms: if > 0.7, it should be visible in the statement.** Don't over-tag.

---

## After Writing All Files

Run this to regenerate the library mind document:

```bash
library mind
```
"""


def _build_reread_prompt(
    md5: str, title: str, author: str, date: str,
    book_slug: str, ext_dir: Path, md_path: Path | None,
    ref_notes: list[Path], context: str, existing: dict[str, str],
    session_num: int, session_filename: str, annotation_filename: str,
    other_books: str,
) -> str:
    """Build the prompt for a context-primed re-reading session."""
    if md_path and md_path.exists():
        md_lines = sum(1 for _ in open(md_path, encoding="utf-8"))
        book_line = f"`{md_path}` ({md_lines:,} lines)"
    else:
        book_line = "NOT AVAILABLE"

    ref_section = ""
    if ref_notes:
        ref_section = "\n**Reference notes:**\n" + "\n".join(f"- `{p}`" for p in ref_notes)

    # Summarize existing extraction
    existing_mind = "(not yet extracted)"
    existing_principles = "(not yet extracted)"
    existing_connections = "(none yet)"

    if "book" in existing:
        mind_m = re.search(r'mind_card:\s*>\s*\n((?:\s+.+\n)*)', existing["book"])
        existing_mind = mind_m.group(1).strip() if mind_m else "(no mind card)"

    if "principles" in existing:
        pids = re.findall(r'id:\s*["\'](.+?)["\']', existing["principles"])
        stmts = re.findall(r'statement:\s*>\s*\n((?:\s+.+\n)*)', existing["principles"])
        items = []
        for i, pid in enumerate(pids):
            stmt = stmts[i].strip().split("\n")[0].strip() if i < len(stmts) else ""
            items.append(f"- `{pid}`: {stmt[:120]}")
        existing_principles = "\n".join(items) if items else "(none)"

    if "connections" in existing:
        conn_froms = re.findall(r'from:\s*["\'](.+?)["\']', existing["connections"])
        conn_tos = re.findall(r'to:\s*["\'](.+?)["\']', existing["connections"])
        conn_items = [f"- {f} → {t}" for f, t in zip(conn_froms, conn_tos)]
        existing_connections = "\n".join(conn_items) if conn_items else "(none)"

    return f"""# Re-Reading Session: {title}

Session #{session_num:03d} — Context-primed re-read
Date: {date}
Context: {context}

## Your Task

Re-read **"{title}"** by {author} through the lens of your current
task/problem. This is NOT a fresh extraction — the base extraction exists.

**Your focus:**
1. **Annotate** existing principles with context-specific relevance and implications
2. **Generate sparks** — insights from the INTERSECTION of this book and your context
3. **Find new connections** visible through this lens but not before
4. **Update** book card or principles ONLY if this reading reveals something missed

## Current Context

{context}

(Expand on this in the session log — what specific problem or decision
prompted this reading? What domains are active?)

## Source Material

**Book text:** {book_line}
{ref_section}

## Existing Extraction

Files at `{ext_dir}/`:

**Mind card:**
{existing_mind}

**Principles:**
{existing_principles}

**Existing connections:**
{existing_connections}

## Output Files

---

### 1. `sessions/{session_filename}` — Session Log

```yaml
session:
  id: "{session_num:03d}"
  date: "{date}"
  context:
    task: "{context}"
    problem: >
      [What specific problem prompted this reading?]
    domains_active: [domain1, domain2]

  depth: "syntopical"

  # What this session produced
  new_principles_found: [count]
  principles_reweighted: [count]
  new_connections_found: [count]
  new_annotations: [count]
  sparks_generated: [count]

  # Ideas from the INTERSECTION of book + context
  # These are the most valuable output — neither in the book alone
  # nor in your task alone, but emergent from their combination
  sparks:
    - insight: >
        [What did you realize by reading this while thinking about
        your current problem?]
      connects_to: ["principle-id-1"]
      actionable: "[What should you DO with this insight?]"
```

---

### 2. `annotations/{annotation_filename}` — Context Annotations

```yaml
context: "{context}"
date: "{date}"

annotations:
  - principle_id: "[id from principles.yaml]"
    relevance: [0.0-1.0]
    note: >
      [What does this principle mean for YOUR situation?
      Don't restate it — interpret it through your lens.]
    implication: >
      [What should you DO differently because of this?]
```

---

### 3. `connections.yaml` — APPEND New Connections (if any)

Only add connections visible through this context lens.
Do NOT duplicate existing connections.

**Other books in library:**

{other_books}

---

### 4. `book.yaml` — UPDATE Only If Needed

If this re-reading reveals the mind_card is missing something important,
update it (maintain ~150 token budget). Otherwise leave it alone.

---

## Quality Standards for Re-Reads

1. **Sparks > annotations.** The intersection insights are more valuable
   than systematic annotations. Prioritize genuine "aha moments."

2. **Don't force relevance.** If a principle isn't relevant to your context,
   skip it. Relevance < 0.3 probably doesn't need an annotation.

3. **Be specific.** "This relates to our design" is useless.
   "This suggests we should X because Y" is useful.

4. **Best re-read connections** link this book to ideas you wouldn't
   normally associate with your current task.

---

## After Writing

```bash
library mind
```
"""


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------

def search_libgen(query: str, search_type: str = "default",
                  ext_filter: str | None = None) -> list[dict]:
    """Search Library Genesis and return a list of book dicts."""
    from libgen_api_enhanced import LibgenSearch

    s = LibgenSearch()
    search_fn = {
        "title": s.search_title,
        "author": s.search_author,
        "default": s.search_default,
    }.get(search_type, s.search_default)

    if ext_filter:
        filter_fn = {
            "title": s.search_title_filtered,
            "author": s.search_author_filtered,
            "default": s.search_default_filtered,
        }.get(search_type, s.search_default_filtered)
        results = filter_fn(query, {"extension": ext_filter}, exact_match=True)
    else:
        results = search_fn(query)

    books = []
    for b in results:
        books.append({
            "md5": b.md5.lower(),
            "libgen_id": b.id,
            "title": b.title,
            "author": b.author,
            "publisher": b.publisher,
            "year": b.year,
            "language": b.language,
            "pages": b.pages,
            "extension": b.extension,
            "size_bytes": _parse_size(b.size),
            "size_human": b.size,
            "mirrors": b.mirrors,
        })
    return books


# ---------------------------------------------------------------------------
# Text extraction (PDF → markdown, EPUB → markdown)
# ---------------------------------------------------------------------------

def _convert_pdf_to_md(pdf_path: Path) -> str | None:
    """Convert a PDF to markdown using pymupdf4llm."""
    try:
        import pymupdf4llm
        return pymupdf4llm.to_markdown(str(pdf_path))
    except Exception as e:
        print(f"PDF conversion failed: {e}", file=sys.stderr)
        return None


def _convert_epub_to_md(epub_path: Path) -> str | None:
    """Convert an EPUB to markdown by extracting HTML content from the zip."""
    import zipfile
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        print("bs4 not installed, cannot convert EPUB.", file=sys.stderr)
        return None

    try:
        texts = []
        with zipfile.ZipFile(epub_path) as zf:
            for name in sorted(zf.namelist()):
                if name.endswith((".xhtml", ".html", ".htm")):
                    soup = BeautifulSoup(zf.read(name), "html.parser")
                    text = soup.get_text(separator="\n", strip=True)
                    if len(text.strip()) > 50:
                        texts.append(text)
        if not texts:
            return None
        return "\n\n---\n\n".join(texts)
    except Exception as e:
        print(f"EPUB conversion failed: {e}", file=sys.stderr)
        return None


def convert_book(book_path: Path) -> Path | None:
    """Convert a downloaded book to markdown. Returns path to .md file or None."""
    ext = book_path.suffix.lower()
    md_path = book_path.with_suffix(".md")

    if md_path.exists():
        return md_path

    if ext == ".pdf":
        text = _convert_pdf_to_md(book_path)
    elif ext in (".epub", ".mobi"):
        text = _convert_epub_to_md(book_path)
    else:
        print(f"No converter for {ext} files.", file=sys.stderr)
        return None

    if not text:
        return None

    md_path.write_text(text, encoding="utf-8")
    return md_path


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------

def _fetch_url(url: str, dest: Path, timeout: int = 30) -> bool:
    """Download a URL to a file. Returns True on success.

    The timeout applies to each read operation (connection + per-chunk).
    """
    import socket
    _rate_limit()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            with open(dest, "wb") as f:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    f.write(chunk)
        return True
    except (urllib.error.URLError, urllib.error.HTTPError, OSError,
            TimeoutError, socket.timeout):
        return False


def _resolve_download_urls(mirrors: list[str], md5: str) -> list[str]:
    """Resolve direct download links from mirrors. Returns list of URLs to try."""
    urls = []

    # Try the library API's resolve method first
    try:
        from libgen_api_enhanced.book import Book
        dummy = Book(
            id="", title="", author="", publisher="", year="",
            language="", pages="", size="", extension="",
            md5=md5, mirrors=mirrors,
            date_added="", date_last_modified=""
        )
        dummy.resolve_direct_download_link()
        if dummy.resolved_download_link:
            urls.append(dummy.resolved_download_link)
    except Exception:
        pass

    # Try library.lol pattern
    lol_url = f"https://library.lol/main/{md5}"
    _rate_limit()
    try:
        req = urllib.request.Request(lol_url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            html = resp.read().decode("utf-8", errors="replace")
        m = re.search(r'href="(https?://[^"]+)"[^>]*>\s*GET\s*<', html, re.IGNORECASE)
        if m and m.group(1) not in urls:
            urls.append(m.group(1))
    except Exception:
        pass

    # Try each mirror page directly
    for mirror_url in mirrors:
        _rate_limit()
        try:
            req = urllib.request.Request(mirror_url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                html = resp.read().decode("utf-8", errors="replace")
            m = re.search(r'href="(https?://[^"]+)"[^>]*>\s*GET\s*<', html, re.IGNORECASE)
            if m and m.group(1) not in urls:
                urls.append(m.group(1))
        except Exception:
            continue

    return urls


def download_book(db: sqlite3.Connection, md5: str, enrich: bool = False) -> dict:
    """Download a book by MD5. Returns status dict."""
    md5 = md5.lower()

    # Check if already in catalog with filepath
    existing = get_book(db, md5)
    if existing and existing.get("downloaded") and existing.get("filepath"):
        full_path = BOOKS_DIR / existing["filepath"]
        if full_path.exists():
            return {"status": "already_downloaded", "filepath": str(full_path), "book": existing}

    # If not in catalog, search for it
    if not existing:
        # Search libgen by MD5 to get metadata
        results = search_libgen(md5, search_type="default")
        match = None
        for r in results:
            if r["md5"] == md5:
                match = r
                break
        if not match:
            return {"status": "error", "message": f"Book with MD5 {md5} not found in search results. Add it to catalog first with 'library search --save'."}
        mirrors = match.pop("mirrors", [])
        match.pop("size_human", None)
        upsert_book(db, match)
        existing = get_book(db, md5)
    else:
        # Build mirrors from known patterns — avoids re-searching libgen
        mirrors = [
            f"https://libgen.li/ads.php?md5={md5}",
            f"https://library.lol/main/{md5}",
        ]

    ext = existing.get("extension", "pdf") or "pdf"

    # Resolve download URLs
    download_urls = _resolve_download_urls(mirrors, md5)
    if not download_urls:
        return {"status": "error", "message": "Could not resolve a download URL from any mirror."}

    # Try each URL until one works
    prefix_dir = BOOKS_DIR / md5[:2]
    prefix_dir.mkdir(parents=True, exist_ok=True)
    final_path = prefix_dir / f"{md5}.{ext}"
    last_error = "All download attempts failed."

    for download_url in download_urls:
        tmp_fd, tmp_path = tempfile.mkstemp(dir=str(prefix_dir), suffix=f".{ext}.tmp")
        os.close(tmp_fd)
        tmp_path = Path(tmp_path)

        try:
            print(f"Trying {download_url}...", file=sys.stderr)
            ok = _fetch_url(download_url, tmp_path, timeout=300)
            if not ok:
                tmp_path.unlink(missing_ok=True)
                continue

            # Verify MD5
            h = hashlib.md5()
            with open(tmp_path, "rb") as f:
                while True:
                    chunk = f.read(65536)
                    if not chunk:
                        break
                    h.update(chunk)
            actual_md5 = h.hexdigest().lower()
            file_size = tmp_path.stat().st_size

            if actual_md5 == md5:
                # Perfect match
                tmp_path.rename(final_path)
                break
            elif file_size < 5000:
                # Tiny file with wrong hash — almost certainly an error page
                print(f"  Skipping: got {file_size} byte error page.", file=sys.stderr)
                tmp_path.unlink(missing_ok=True)
                last_error = f"All mirrors returned error pages (last: {file_size} bytes)."
                continue
            else:
                # Large file, hash mismatch — likely the right content
                print(f"  Warning: MD5 mismatch (got {actual_md5}), but file is {file_size} bytes. Keeping.", file=sys.stderr)
                tmp_path.rename(final_path)
                break

        except Exception as e:
            tmp_path.unlink(missing_ok=True)
            last_error = str(e)
            continue
    else:
        return {"status": "error", "message": last_error}

    # Update catalog
    rel_path = f"{md5[:2]}/{md5}.{ext}"
    upsert_book(db, {
        "md5": md5,
        "filepath": rel_path,
        "downloaded": 1,
        "size_bytes": final_path.stat().st_size,
    })

    # Convert to markdown
    md_path = convert_book(final_path)
    if md_path:
        print(f"Converted to {md_path.name} ({md_path.stat().st_size:,} bytes)", file=sys.stderr)

    if enrich:
        _enrich_book(db, md5)

    book = get_book(db, md5)
    return {"status": "ok", "filepath": str(final_path), "md_path": str(md_path) if md_path else None, "book": book}


# ---------------------------------------------------------------------------
# Open Library enrichment
# ---------------------------------------------------------------------------

def _enrich_book(db: sqlite3.Connection, md5: str) -> bool:
    """Enrich a cataloged book with Open Library metadata."""
    book = get_book(db, md5)
    if not book:
        return False

    title = book.get("title", "")
    author = book.get("author", "")
    if not title:
        return False

    # Clean title for better OL matching — strip edition suffixes
    clean_title = re.sub(r'\s+(2nd|3rd|\d+th)\s+Edition.*$', '', title, flags=re.IGNORECASE).strip()
    # Use first author only
    clean_author = re.split(r'[,;]', author)[0].strip() if author else ""

    _rate_limit()
    import urllib.parse
    query_params = {"title": clean_title, "limit": "1", "fields": "key,subject,description,isbn"}
    if clean_author:
        query_params["author"] = clean_author
    params = urllib.parse.urlencode(query_params)
    url = f"https://openlibrary.org/search.json?{params}"

    try:
        req = urllib.request.Request(url, headers={"User-Agent": "OpenClaw/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return False

    docs = data.get("docs", [])
    if not docs:
        return False

    doc = docs[0]
    updates: dict = {"md5": md5}

    subjects = doc.get("subject", [])
    if subjects:
        updates["subjects"] = ", ".join(subjects[:10])

    desc = doc.get("description")
    if isinstance(desc, dict):
        desc = desc.get("value", "")
    if desc:
        updates["description"] = desc[:2000]

    isbns = doc.get("isbn", [])
    if isbns:
        updates["isbn"] = isbns[0]

    ol_key = doc.get("key")
    if ol_key:
        updates["ol_key"] = ol_key

    if len(updates) > 1:
        upsert_book(db, updates)
        return True
    return False


# ---------------------------------------------------------------------------
# Formatters
# ---------------------------------------------------------------------------

def _format_book_table(books: list[dict]) -> str:
    """Format books as a human-readable table."""
    if not books:
        return "No results."

    lines = []
    for i, b in enumerate(books, 1):
        size = b.get("size_human") or _format_size(b.get("size_bytes"))
        dl = " [downloaded]" if b.get("downloaded") else ""
        lines.append(
            f"{i:>3}. {b['title'][:70]}\n"
            f"     Author: {b.get('author', 'Unknown')[:50]}  |  "
            f"Year: {b.get('year', '?')}  |  "
            f"Format: {b.get('extension', '?')}  |  "
            f"Size: {size}{dl}\n"
            f"     MD5: {b['md5']}"
        )
    return "\n".join(lines)


def _format_size(size_bytes: int | None) -> str:
    """Format bytes as human-readable."""
    if not size_bytes:
        return "?"
    for unit in ("B", "KB", "MB", "GB"):
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}" if isinstance(size_bytes, float) else f"{size_bytes} {unit}"
        size_bytes = size_bytes / 1024
    return f"{size_bytes:.1f} TB"


# ---------------------------------------------------------------------------
# CLI commands
# ---------------------------------------------------------------------------

def cmd_search(args: argparse.Namespace) -> None:
    """Search Library Genesis."""
    results = search_libgen(args.query, search_type=args.type, ext_filter=args.format)

    if args.save:
        db = get_db()
        for b in results:
            book = {k: v for k, v in b.items() if k not in ("mirrors", "size_human")}
            upsert_book(db, book)
        db.close()
        print(f"Saved {len(results)} results to catalog.", file=sys.stderr)

    if args.json:
        # Strip mirrors from JSON output (not useful for agents)
        clean = [{k: v for k, v in b.items() if k != "mirrors"} for b in results]
        print(json.dumps(clean, indent=2))
    else:
        print(_format_book_table(results))


def cmd_download(args: argparse.Namespace) -> None:
    """Download a book by MD5."""
    db = get_db()
    result = download_book(db, args.md5, enrich=args.enrich)
    db.close()

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        status = result["status"]
        if status == "ok":
            print(f"Downloaded: {result['filepath']}")
        elif status == "already_downloaded":
            print(f"Already downloaded: {result['filepath']}")
        else:
            print(f"Error: {result.get('message', 'Unknown error')}", file=sys.stderr)
            sys.exit(1)


def cmd_list(args: argparse.Namespace) -> None:
    """Query the local catalog."""
    db = get_db()
    results = list_books(db, query=args.query, downloaded_only=args.downloaded,
                         ext=args.format)
    db.close()

    if args.json:
        print(json.dumps(results, indent=2))
    else:
        print(_format_book_table(results))


def cmd_info(args: argparse.Namespace) -> None:
    """Show full metadata for one book."""
    db = get_db()
    book = get_book(db, args.md5)
    db.close()

    if not book:
        print(f"No book found with MD5 prefix '{args.md5}'.", file=sys.stderr)
        sys.exit(1)

    if args.json:
        print(json.dumps(book, indent=2))
    else:
        for k, v in book.items():
            if v is not None and v != "":
                print(f"  {k:>12}: {v}")


def cmd_convert(args: argparse.Namespace) -> None:
    """Convert downloaded book(s) to markdown."""
    db = get_db()

    if args.md5:
        book = get_book(db, args.md5)
        if not book or not book.get("filepath"):
            print(f"No downloaded book found for '{args.md5}'.", file=sys.stderr)
            sys.exit(1)
        books_to_convert = [book]
    else:
        books_to_convert = list_books(db, downloaded_only=True)

    db.close()

    converted = 0
    skipped = 0
    failed = 0
    for book in books_to_convert:
        filepath = BOOKS_DIR / book["filepath"]
        md_path = filepath.with_suffix(".md")
        if md_path.exists():
            skipped += 1
            continue
        result = convert_book(filepath)
        if result:
            converted += 1
            print(f"  Converted: {book['title'][:60]} → {result.name} ({result.stat().st_size:,} bytes)")
        else:
            failed += 1
            print(f"  Failed: {book['title'][:60]}")

    print(f"\nDone: {converted} converted, {skipped} already done, {failed} failed.", file=sys.stderr)


def cmd_export(args: argparse.Namespace) -> None:
    """Export the full catalog."""
    db = get_db()
    books = list_books(db)
    db.close()

    if not books:
        print("Catalog is empty.", file=sys.stderr)
        return

    if args.format == "csv":
        writer = csv.DictWriter(sys.stdout, fieldnames=books[0].keys())
        writer.writeheader()
        writer.writerows(books)
    else:
        print(json.dumps(books, indent=2))


def cmd_research(args: argparse.Namespace) -> None:
    """Prepare a research session for a book."""
    db = get_db()
    book = get_book(db, args.md5)
    db.close()

    if not book:
        print(f"No book found with MD5 prefix '{args.md5}'.", file=sys.stderr)
        sys.exit(1)

    md5 = book["md5"]
    title = book.get("title", "Unknown")
    author = book.get("author", "Unknown")
    year = book.get("year", "?")
    book_slug = _slugify(title)
    date = time.strftime("%Y-%m-%d")

    # Create extraction directories
    ext_dir = EXTRACTIONS_DIR / md5
    sessions_dir = ext_dir / "sessions"
    annotations_dir = ext_dir / "annotations"
    for d in [ext_dir, sessions_dir, annotations_dir]:
        d.mkdir(parents=True, exist_ok=True)

    # Find book markdown
    md_path = None
    if book.get("filepath"):
        book_path = BOOKS_DIR / book["filepath"]
        candidate = book_path.with_suffix(".md")
        if candidate.exists():
            md_path = candidate

    # Determine first read vs re-read
    existing_book_yaml = ext_dir / "book.yaml"
    is_first_read = not existing_book_yaml.exists()

    # Count sessions
    existing_sessions = sorted(sessions_dir.glob("*.yaml"))
    session_num = len(existing_sessions) + 1

    # Ensure starter atoms exist
    if not ATOMS_PATH.exists():
        _create_starter_atoms()

    # Reference notes
    ref_notes = _find_reference_notes(title)

    # Atoms vocabulary
    atoms_text = ATOMS_PATH.read_text(encoding="utf-8") if ATOMS_PATH.exists() else ""

    # Other books summary
    other_books = _get_other_books_summary(md5)

    # Build prompt
    if is_first_read:
        prompt = _build_first_read_prompt(
            md5=md5, title=title, author=author, year=year, date=date,
            book_slug=book_slug, ext_dir=ext_dir, md_path=md_path,
            ref_notes=ref_notes, atoms_text=atoms_text, other_books=other_books,
        )
    else:
        context = args.context or "(general re-read, no specific context)"
        existing = _load_existing_extraction(ext_dir)
        session_slug = _slugify(args.context) if args.context else f"reread-{session_num}"
        session_filename = f"{session_num:03d}_{session_slug}.yaml"
        annotation_filename = f"{session_slug}.yaml"
        prompt = _build_reread_prompt(
            md5=md5, title=title, author=author, date=date,
            book_slug=book_slug, ext_dir=ext_dir, md_path=md_path,
            ref_notes=ref_notes, context=context, existing=existing,
            session_num=session_num, session_filename=session_filename,
            annotation_filename=annotation_filename, other_books=other_books,
        )

    # Write prompt file
    prompt_path = ext_dir / "_prompt.md"
    prompt_path.write_text(prompt, encoding="utf-8")

    result = {
        "md5": md5,
        "title": title,
        "extraction_dir": str(ext_dir),
        "prompt_file": str(prompt_path),
        "book_markdown": str(md_path) if md_path else None,
        "is_first_read": is_first_read,
        "session_number": session_num,
        "context": args.context,
        "reference_notes": [str(p) for p in ref_notes],
    }

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        read_type = "first read" if is_first_read else "context-primed re-read"
        print(f"Research session prepared: {title}")
        print(f"  Type:           {read_type} (session #{session_num})")
        print(f"  Extraction dir: {ext_dir}")
        print(f"  Prompt file:    {prompt_path}")
        if md_path:
            print(f"  Book markdown:  {md_path}")
        if ref_notes:
            print(f"  Reference notes: {len(ref_notes)} files found")
        if args.context:
            print(f"  Context:        {args.context}")
        print(f"\nNext: read the prompt file, read the book, write the YAML outputs.")


def cmd_mind(args: argparse.Namespace) -> None:
    """Regenerate the library mind document from all book extractions."""
    if not EXTRACTIONS_DIR.exists():
        print("No extractions found.", file=sys.stderr)
        sys.exit(1)

    entries = []
    for d in sorted(EXTRACTIONS_DIR.iterdir()):
        if not d.is_dir():
            continue
        book_yaml = d / "book.yaml"
        if not book_yaml.exists():
            continue
        content = book_yaml.read_text(encoding="utf-8")

        # Extract fields with simple regex (avoids PyYAML dependency)
        title_m = re.search(r'title:\s*["\']?(.+?)["\']?\s*$', content, re.M)
        author_m = re.search(r'author:\s*["\']?(.+?)["\']?\s*$', content, re.M)
        mind_m = re.search(r'mind_card:\s*>\s*\n((?:\s+.+\n)*)', content)

        title = title_m.group(1).strip() if title_m else d.name
        author = author_m.group(1).strip() if author_m else "Unknown"
        mind_card = mind_m.group(1).strip() if mind_m else None

        if not mind_card:
            continue

        # Count tokens roughly (words * 1.3)
        token_est = int(len(mind_card.split()) * 1.3)
        entries.append({
            "md5": d.name,
            "title": title,
            "author": author,
            "mind_card": mind_card,
            "tokens": token_est,
        })

    if not entries:
        print("No book cards with mind_cards found.", file=sys.stderr)
        sys.exit(1)

    # Build the library mind document
    total_tokens = sum(e["tokens"] for e in entries)
    lines = [
        "# Library Mind — OpenClaw Knowledge Base",
        f"# Auto-generated from {len(entries)} book extractions. ~{total_tokens} tokens total.",
        "# Load this as context for any agent that needs library awareness.",
        "",
    ]
    for e in entries:
        lines.append(f"## {e['title']} ({e['author']})")
        lines.append(f"<!-- md5: {e['md5']} | ~{e['tokens']} tokens -->")
        lines.append(e["mind_card"])
        lines.append("")

    LIBRARY_MIND_PATH.parent.mkdir(parents=True, exist_ok=True)
    LIBRARY_MIND_PATH.write_text("\n".join(lines), encoding="utf-8")

    result = {
        "books": len(entries),
        "total_tokens_est": total_tokens,
        "output": str(LIBRARY_MIND_PATH),
    }

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"Library mind regenerated: {len(entries)} books, ~{total_tokens} tokens")
        print(f"  Output: {LIBRARY_MIND_PATH}")
        for e in entries:
            print(f"  - {e['title']} (~{e['tokens']} tokens)")


def _create_starter_atoms() -> None:
    """Create the starter atom vocabulary if it doesn't exist."""
    starter = """\
# Conceptual Atoms — Shared Vocabulary
# Abstract dynamics and patterns that appear across domains.
# Each atom is a fundamental force/mechanism/pattern.
# Grows as more books are read. Add new atoms only when nothing fits.

# --- Structural dynamics ---
creative_destruction:
  description: New structures emerge by destroying old ones
local_vs_global_optima:
  description: Optimizing locally prevents reaching global optimum
path_dependence:
  description: History constrains future options; early choices lock in
selection_pressure:
  description: Environmental forces shape what survives and what dies
phase_transition:
  description: Gradual quantitative change leads to sudden qualitative shift
emergence:
  description: System behavior not predictable from components alone
positive_feedback:
  description: Self-reinforcing loop; success breeds success (or failure breeds failure)
negative_feedback:
  description: Self-correcting forces that maintain equilibrium
compounding:
  description: Small consistent effects accumulate exponentially over time
diminishing_returns:
  description: Each additional unit of input yields less additional output
network_effects:
  description: Value of system increases with number of participants
red_queen_effect:
  description: Must keep running (improving) just to stay in place relative to competitors
reflexivity:
  description: Observer/participant affects the system being observed

# --- Information dynamics ---
asymmetric_information:
  description: Parties in an interaction have different knowledge
signal_vs_noise:
  description: Distinguishing meaningful patterns from randomness
information_cascade:
  description: People follow others' actions rather than their own private information
legibility_trap:
  description: Making things measurable/legible destroys what made them work
goodharts_law:
  description: When a measure becomes a target it ceases to be a good measure
survivorship_bias:
  description: Seeing only winners distorts understanding of success/failure
anchoring:
  description: First information disproportionately shapes subsequent judgment
regression_to_mean:
  description: Extreme outcomes tend to be followed by more average ones

# --- Agency and incentive dynamics ---
principal_agent:
  description: Interests diverge between the one who delegates and the one who acts
moral_hazard:
  description: Insulation from consequences changes behavior for the worse
adverse_selection:
  description: Information asymmetry distorts who chooses to participate
skin_in_the_game:
  description: Decision-makers must bear the consequences of their decisions
coordination_failure:
  description: Everyone would benefit from cooperating but individually cannot
tragedy_of_commons:
  description: Individual rationality degrades shared resources
free_rider_problem:
  description: Individuals benefit from collective goods without contributing
sunk_cost_trap:
  description: Past investment irrationally influences future decisions
loss_aversion:
  description: Losses hurt disproportionately more than equivalent gains feel good
status_quo_bias:
  description: Preference for current state even when alternatives are better
explore_exploit_tradeoff:
  description: Tension between learning new things and using what you already know

# --- Design and strategy dynamics ---
optionality:
  description: Value of keeping future choices open
antifragility:
  description: System gains from disorder, stress, and volatility
convexity:
  description: Asymmetric payoff — limited downside, unlimited upside
barbell_strategy:
  description: Combining extreme safety with extreme risk, nothing in the middle
via_negativa:
  description: Improvement through removal rather than addition
chestertons_fence:
  description: Don't remove something until you understand why it exists
second_order_effects:
  description: The consequences of consequences; indirect/delayed impacts
leverage_point:
  description: Small intervention in the right place shifts the whole system
minimal_viable_structure:
  description: The least structure needed for the system to function
"""
    ATOMS_PATH.parent.mkdir(parents=True, exist_ok=True)
    ATOMS_PATH.write_text(starter, encoding="utf-8")
    print(f"Created starter atom vocabulary: {ATOMS_PATH}", file=sys.stderr)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        prog="library",
        description="Book query & storage system for OpenClaw",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # search
    p_search = sub.add_parser("search", help="Search Library Genesis")
    p_search.add_argument("query", help="Search query")
    p_search.add_argument("--type", choices=["title", "author", "default"], default="default",
                          help="Search type (default: default)")
    p_search.add_argument("--format", default=None, help="Filter by file extension (pdf, epub, etc.)")
    p_search.add_argument("--save", action="store_true", help="Save results to local catalog")
    p_search.add_argument("--json", action="store_true", help="JSON output")

    # download
    p_dl = sub.add_parser("download", help="Download a book by MD5")
    p_dl.add_argument("md5", help="Book MD5 hash (full or prefix)")
    p_dl.add_argument("--enrich", action="store_true", help="Enrich with Open Library metadata")
    p_dl.add_argument("--json", action="store_true", help="JSON output")

    # list
    p_list = sub.add_parser("list", help="Query local catalog")
    p_list.add_argument("query", nargs="?", default=None, help="FTS5 search query")
    p_list.add_argument("--downloaded", action="store_true", help="Only show downloaded books")
    p_list.add_argument("--format", default=None, help="Filter by extension")
    p_list.add_argument("--json", action="store_true", help="JSON output")

    # info
    p_info = sub.add_parser("info", help="Full metadata for one book")
    p_info.add_argument("md5", help="Book MD5 (full or prefix)")
    p_info.add_argument("--json", action="store_true", help="JSON output")

    # convert
    p_conv = sub.add_parser("convert", help="Convert downloaded book(s) to markdown")
    p_conv.add_argument("md5", nargs="?", default=None,
                        help="Book MD5 (full or prefix). Omit to convert all downloaded books.")

    # export
    p_export = sub.add_parser("export", help="Export full catalog")
    p_export.add_argument("--format", choices=["json", "csv"], default="json",
                          help="Export format (default: json)")

    # research
    p_research = sub.add_parser("research", help="Prepare a deep reading research session")
    p_research.add_argument("md5", help="Book MD5 (full or prefix)")
    p_research.add_argument("--context", default=None,
                            help="Current task/problem context for a re-read")
    p_research.add_argument("--json", action="store_true", help="JSON output")

    # mind
    p_mind = sub.add_parser("mind", help="Regenerate library mind from all extractions")
    p_mind.add_argument("--json", action="store_true", help="JSON output")

    args = parser.parse_args()
    {
        "search": cmd_search,
        "download": cmd_download,
        "list": cmd_list,
        "info": cmd_info,
        "convert": cmd_convert,
        "export": cmd_export,
        "research": cmd_research,
        "mind": cmd_mind,
    }[args.command](args)


if __name__ == "__main__":
    main()
