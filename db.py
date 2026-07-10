import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterable

from config import DB_PATH, DATA_DIR

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    source          TEXT NOT NULL,
    source_kind     TEXT NOT NULL,          -- model | paper | blog | news | benchmark | repo | post
    url             TEXT NOT NULL UNIQUE,
    title           TEXT NOT NULL,
    author          TEXT,
    published_at    TEXT,                   -- ISO8601 UTC
    fetched_at      TEXT NOT NULL,          -- ISO8601 UTC
    raw_text        TEXT,
    summary         TEXT,
    category        TEXT,                   -- from taxonomy (LLM, TTS, T2V, ...)
    modality        TEXT,                   -- text|image|audio|video|3d|multimodal|robotics|science
    size_class      TEXT,                   -- nano|small|mid|large|frontier|unknown
    license         TEXT,
    org             TEXT,
    importance      INTEGER,                -- 1..10
    entities_json   TEXT,                   -- JSON list of extracted entities
    cluster_id      INTEGER,                -- set by embedding dedup
    metadata_json   TEXT
);

CREATE INDEX IF NOT EXISTS idx_items_fetched_at ON items(fetched_at);
CREATE INDEX IF NOT EXISTS idx_items_published_at ON items(published_at);
CREATE INDEX IF NOT EXISTS idx_items_source ON items(source);
CREATE INDEX IF NOT EXISTS idx_items_category ON items(category);
CREATE INDEX IF NOT EXISTS idx_items_cluster ON items(cluster_id);

CREATE TABLE IF NOT EXISTS source_state (
    source          TEXT PRIMARY KEY,
    last_run_at     TEXT,
    last_success_at TEXT,
    last_error      TEXT,
    items_count     INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS digests (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    digest_date     TEXT NOT NULL UNIQUE,   -- YYYY-MM-DD
    generated_at    TEXT NOT NULL,
    item_count      INTEGER,
    html_path       TEXT,
    sent_at         TEXT
);
"""


@contextmanager
def conn():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init_db():
    with conn() as c:
        c.executescript(SCHEMA)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def save_items(items: Iterable) -> tuple[int, int]:
    """Insert items into the DB. Returns (new_count, dup_count).

    Items already stored (matched by URL) are skipped — that's our dedup.
    """
    new = 0
    dup = 0
    with conn() as c:
        for it in items:
            row = it.to_row()
            cur = c.execute(
                """
                INSERT OR IGNORE INTO items
                    (source, source_kind, url, title, author, published_at,
                     fetched_at, raw_text, org, metadata_json)
                VALUES
                    (:source, :source_kind, :url, :title, :author, :published_at,
                     :fetched_at, :raw_text, :org, :metadata_json)
                """,
                {
                    "source": row["source"],
                    "source_kind": row["source_kind"],
                    "url": row["url"],
                    "title": row["title"],
                    "author": row.get("author"),
                    "published_at": row.get("published_at"),
                    "fetched_at": row["fetched_at"],
                    "raw_text": row.get("raw_text"),
                    "org": row.get("org"),
                    "metadata_json": json.dumps(row.get("metadata") or {}),
                },
            )
            if cur.rowcount:
                new += 1
            else:
                dup += 1
    return new, dup


def record_source_run(source: str, items_count: int, error: str | None = None) -> None:
    now = _now_iso()
    with conn() as c:
        c.execute(
            """
            INSERT INTO source_state (source, last_run_at, last_success_at, last_error, items_count)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(source) DO UPDATE SET
                last_run_at = excluded.last_run_at,
                last_success_at = COALESCE(excluded.last_success_at, source_state.last_success_at),
                last_error = excluded.last_error,
                items_count = source_state.items_count + excluded.items_count
            """,
            (source, now, None if error else now, error, items_count),
        )


def source_states() -> list[sqlite3.Row]:
    with conn() as c:
        return list(c.execute("SELECT * FROM source_state ORDER BY source"))


def recent_items(hours: int = 24, limit: int = 500) -> list[sqlite3.Row]:
    """Items first seen (fetched_at) within the last N hours."""
    cutoff = (datetime.now(timezone.utc).timestamp() - hours * 3600)
    cutoff_iso = datetime.fromtimestamp(cutoff, tz=timezone.utc).isoformat()
    with conn() as c:
        return list(c.execute(
            "SELECT * FROM items WHERE fetched_at >= ? ORDER BY published_at DESC LIMIT ?",
            (cutoff_iso, limit),
        ))


def total_items() -> int:
    with conn() as c:
        return c.execute("SELECT COUNT(*) FROM items").fetchone()[0]


def unclassified_models(limit: int = 1000) -> list[sqlite3.Row]:
    with conn() as c:
        return list(c.execute(
            "SELECT * FROM items WHERE source_kind='model' AND category IS NULL ORDER BY id DESC LIMIT ?",
            (limit,),
        ))


def update_classification(item_id: int, category: str, modality: str) -> None:
    with conn() as c:
        c.execute(
            "UPDATE items SET category=?, modality=? WHERE id=?",
            (category, modality, item_id),
        )


def category_counts() -> list[tuple[str, int]]:
    with conn() as c:
        return list(c.execute(
            "SELECT category, COUNT(*) FROM items WHERE category IS NOT NULL "
            "GROUP BY category ORDER BY COUNT(*) DESC"
        ))


if __name__ == "__main__":
    init_db()
    print(f"Initialized DB at {DB_PATH}")
