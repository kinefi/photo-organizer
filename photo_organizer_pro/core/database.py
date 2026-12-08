import sqlite3
import json
from pathlib import Path
from typing import Optional
import numpy as np


class CacheDatabase:
    """Hash, EXIF, CLIP embedding ve yeniden adlandırma geçmişini saklayan SQLite yöneticisi."""

    def __init__(self, db_path: str | Path = "photo_cache.db"):
        self.db_path = str(db_path)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS files (
                    path TEXT PRIMARY KEY,
                    size INTEGER NOT NULL,
                    mtime REAL NOT NULL,
                    partial_hash TEXT,
                    full_hash TEXT,
                    dhash TEXT,
                    phash TEXT,
                    exif_date TEXT,
                    width INTEGER,
                    height INTEGER,
                    clip_embedding BLOB
                );

                CREATE INDEX IF NOT EXISTS idx_files_size ON files(size);
                CREATE INDEX IF NOT EXISTS idx_files_full_hash ON files(full_hash);

                CREATE TABLE IF NOT EXISTS rename_batches (
                    batch_id TEXT PRIMARY KEY,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    operations_json TEXT NOT NULL
                );
                """
            )

    def get_cached_file(self, path: str, size: int, mtime: float) -> Optional[dict]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM files WHERE path = ? AND size = ? AND ABS(mtime - ?) < 0.001",
                (path, size, mtime),
            ).fetchone()
            return dict(row) if row else None

    def upsert_file(
        self,
        path: str,
        size: int,
        mtime: float,
        partial_hash: Optional[str] = None,
        full_hash: Optional[str] = None,
        dhash: Optional[str] = None,
        phash: Optional[str] = None,
        exif_date: Optional[str] = None,
        width: Optional[int] = None,
        height: Optional[int] = None,
        clip_embedding: Optional[np.ndarray] = None,
    ) -> None:
        emb_blob = clip_embedding.astype(np.float32).tobytes() if clip_embedding is not None else None
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO files (
                    path, size, mtime, partial_hash, full_hash,
                    dhash, phash, exif_date, width, height, clip_embedding
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(path) DO UPDATE SET
                    size = excluded.size,
                    mtime = excluded.mtime,
                    partial_hash = COALESCE(excluded.partial_hash, files.partial_hash),
                    full_hash = COALESCE(excluded.full_hash, files.full_hash),
                    dhash = COALESCE(excluded.dhash, files.dhash),
                    phash = COALESCE(excluded.phash, files.phash),
                    exif_date = COALESCE(excluded.exif_date, files.exif_date),
                    width = COALESCE(excluded.width, files.width),
                    height = COALESCE(excluded.height, files.height),
                    clip_embedding = COALESCE(excluded.clip_embedding, files.clip_embedding)
                """,
                (
                    path,
                    size,
                    mtime,
                    partial_hash,
                    full_hash,
                    dhash,
                    phash,
                    exif_date,
                    width,
                    height,
                    emb_blob,
                ),
            )

    def save_rename_batch(self, batch_id: str, operations: list[tuple[str, str]]) -> None:
        """operations: [(old_path, new_path), ...]"""
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO rename_batches (batch_id, operations_json) VALUES (?, ?)",
                (batch_id, json.dumps(operations, ensure_ascii=False)),
            )

    def pop_last_rename_batch(self) -> Optional[list[tuple[str, str]]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT batch_id, operations_json FROM rename_batches ORDER BY rowid DESC LIMIT 1"
            ).fetchone()
            if not row:
                return None
            conn.execute("DELETE FROM rename_batches WHERE batch_id = ?", (row["batch_id"],))
            return [tuple(pair) for pair in json.loads(row["operations_json"])]

    def prune_missing_files(self, valid_paths: set[str]) -> int:
        with self._connect() as conn:
            rows = conn.execute("SELECT path FROM files").fetchall()
            to_delete = [(r["path"],) for r in rows if r["path"] not in valid_paths]
            if to_delete:
                conn.executemany("DELETE FROM files WHERE path = ?", to_delete)
            return len(to_delete)
