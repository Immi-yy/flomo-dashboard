"""SQLite 存储层。"""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime
from typing import Iterable

SCHEMA = """
CREATE TABLE IF NOT EXISTS memos (
    id          TEXT PRIMARY KEY,
    created_at  TEXT NOT NULL,
    content     TEXT NOT NULL,
    tags        TEXT NOT NULL DEFAULT '[]',
    source      TEXT DEFAULT '',
    images      INTEGER DEFAULT 0,
    refs        INTEGER DEFAULT 0,
    chars       INTEGER DEFAULT 0,
    imported_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_memos_created ON memos(created_at);

CREATE TABLE IF NOT EXISTS imports (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    imported_at TEXT NOT NULL,
    filename    TEXT,
    kind        TEXT,
    added       INTEGER DEFAULT 0,
    updated     INTEGER DEFAULT 0,
    total       INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


def connect(db_path: str) -> sqlite3.Connection:
    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def upsert_memos(conn: sqlite3.Connection, memos: Iterable[dict]) -> tuple[int, int, int]:
    """按 id 幂等写入，返回 (新增, 更新, 总数)。"""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    added = updated = 0
    total = 0
    for memo in memos:
        total += 1
        row = conn.execute("SELECT content, tags FROM memos WHERE id = ?", (memo["id"],)).fetchone()
        if row is None:
            conn.execute(
                """INSERT INTO memos (id, created_at, content, tags, source, images, refs, chars, imported_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    memo["id"],
                    memo["created_at"],
                    memo["content"],
                    json.dumps(memo["tags"], ensure_ascii=False),
                    memo.get("source", ""),
                    memo.get("images", 0),
                    memo.get("refs", 0),
                    memo.get("chars", len(memo["content"])),
                    now,
                ),
            )
            added += 1
        else:
            if row["content"] != memo["content"] or row["tags"] != json.dumps(memo["tags"], ensure_ascii=False):
                conn.execute(
                    "UPDATE memos SET content=?, tags=?, chars=?, imported_at=? WHERE id=?",
                    (memo["content"], json.dumps(memo["tags"], ensure_ascii=False),
                     memo.get("chars", 0), now, memo["id"]),
                )
                updated += 1
    conn.commit()
    return added, updated, total


def log_import(conn, filename: str, kind: str, added: int, updated: int, total: int) -> None:
    conn.execute(
        "INSERT INTO imports (imported_at, filename, kind, added, updated, total) VALUES (?,?,?,?,?,?)",
        (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), filename, kind, added, updated, total),
    )
    conn.commit()


def last_import(conn):
    row = conn.execute("SELECT * FROM imports ORDER BY id DESC LIMIT 1").fetchone()
    return dict(row) if row else None


def load_memos(conn) -> list[dict]:
    rows = conn.execute(
        "SELECT id, created_at, content, tags, source, images, refs, chars FROM memos ORDER BY created_at"
    ).fetchall()
    out = []
    for r in rows:
        try:
            tags = json.loads(r["tags"])
        except json.JSONDecodeError:
            tags = []
        out.append(
            {
                "id": r["id"],
                "created_at": r["created_at"],
                "content": r["content"],
                "tags": tags,
                "source": r["source"] or "",
                "images": r["images"],
                "refs": r["refs"],
                "chars": r["chars"] or len(r["content"]),
            }
        )
    return out


def count_memos(conn) -> int:
    return conn.execute("SELECT COUNT(*) AS n FROM memos").fetchone()["n"]


def clear_all(conn) -> None:
    conn.execute("DELETE FROM memos")
    conn.commit()
