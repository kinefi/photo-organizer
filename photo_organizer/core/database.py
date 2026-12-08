import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import numpy as np

# Bump when derived data in the cache becomes invalid.
CACHE_VERSION = 1


class CacheDatabase:
    """SQLite store for hashes, EXIF, GPS, XMP, blur scores and file operation history."""

    def __init__(self, db_path: str | Path = "photo_cache.db"):
        self.db_path = str(db_path)
        self._init_db()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """Commit or roll back, and always close the connection."""
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            with conn:
                yield conn
        finally:
            conn.close()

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
                    camera_model TEXT,
                    width INTEGER,
                    height INTEGER,
                    blur_score REAL,
                    is_raw INTEGER DEFAULT 0,
                    latitude REAL,
                    longitude REAL,
                    country TEXT,
                    city TEXT,
                    xmp_rating INTEGER DEFAULT 0,
                    xmp_label TEXT,
                    xmp_tags TEXT,
                    clip_embedding BLOB
                );

                CREATE INDEX IF NOT EXISTS idx_files_size ON files(size);
                CREATE INDEX IF NOT EXISTS idx_files_full_hash ON files(full_hash);

                CREATE TABLE IF NOT EXISTS file_batches (
                    batch_id TEXT PRIMARY KEY,
                    action_type TEXT NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    operations_json TEXT NOT NULL
                );
                """
            )
            existing_cols = {
                row["name"] for row in conn.execute("PRAGMA table_info(files)").fetchall()
            }
            migrations = {
                "camera_model": "TEXT",
                "blur_score": "REAL",
                "is_raw": "INTEGER DEFAULT 0",
                "latitude": "REAL",
                "longitude": "REAL",
                "country": "TEXT",
                "city": "TEXT",
                "xmp_rating": "INTEGER DEFAULT 0",
                "xmp_label": "TEXT",
                "xmp_tags": "TEXT",
            }
            for col_name, col_type in migrations.items():
                if col_name not in existing_cols:
                    conn.execute(f"ALTER TABLE files ADD COLUMN {col_name} {col_type};")
            if conn.execute("PRAGMA user_version").fetchone()[0] < CACHE_VERSION:
                # 0.4.0 and earlier may have cached stale hashes and wrong EXIF dates.
                # The undo history (file_batches) is kept.
                conn.execute("DELETE FROM files")
                conn.execute(f"PRAGMA user_version = {CACHE_VERSION}")

    def get_cached_file(self, path: str, size: int, mtime: float) -> dict | None:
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
        partial_hash: str | None = None,
        full_hash: str | None = None,
        dhash: str | None = None,
        phash: str | None = None,
        exif_date: str | None = None,
        camera_model: str | None = None,
        width: int | None = None,
        height: int | None = None,
        blur_score: float | None = None,
        is_raw: int | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        country: str | None = None,
        city: str | None = None,
        xmp_rating: int | None = None,
        xmp_label: str | None = None,
        xmp_tags: str | None = None,
        clip_embedding: np.ndarray | None = None,
    ) -> None:
        emb_blob = (
            clip_embedding.astype(np.float32).tobytes() if clip_embedding is not None else None
        )
        with self._connect() as conn:
            # A changed file must not inherit old hash, embedding or GPS values.
            conn.execute(
                "DELETE FROM files WHERE path = ? AND (size != ? OR ABS(mtime - ?) >= 0.001)",
                (path, size, mtime),
            )
            conn.execute(
                """
                INSERT INTO files (
                    path, size, mtime, partial_hash, full_hash,
                    dhash, phash, exif_date, camera_model, width, height,
                    blur_score, is_raw, latitude, longitude, country, city,
                    xmp_rating, xmp_label, xmp_tags, clip_embedding
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(path) DO UPDATE SET
                    size = excluded.size,
                    mtime = excluded.mtime,
                    partial_hash = COALESCE(excluded.partial_hash, files.partial_hash),
                    full_hash = COALESCE(excluded.full_hash, files.full_hash),
                    dhash = COALESCE(excluded.dhash, files.dhash),
                    phash = COALESCE(excluded.phash, files.phash),
                    exif_date = COALESCE(excluded.exif_date, files.exif_date),
                    camera_model = COALESCE(excluded.camera_model, files.camera_model),
                    width = COALESCE(excluded.width, files.width),
                    height = COALESCE(excluded.height, files.height),
                    blur_score = COALESCE(excluded.blur_score, files.blur_score),
                    is_raw = COALESCE(excluded.is_raw, files.is_raw),
                    latitude = COALESCE(excluded.latitude, files.latitude),
                    longitude = COALESCE(excluded.longitude, files.longitude),
                    country = COALESCE(excluded.country, files.country),
                    city = COALESCE(excluded.city, files.city),
                    xmp_rating = COALESCE(excluded.xmp_rating, files.xmp_rating),
                    xmp_label = COALESCE(excluded.xmp_label, files.xmp_label),
                    xmp_tags = COALESCE(excluded.xmp_tags, files.xmp_tags),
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
                    camera_model,
                    width,
                    height,
                    blur_score,
                    is_raw,
                    latitude,
                    longitude,
                    country,
                    city,
                    xmp_rating,
                    xmp_label,
                    xmp_tags,
                    emb_blob,
                ),
            )

    def save_file_batch(
        self, batch_id: str, action_type: str, operations: list[tuple[str, str]]
    ) -> None:
        """action_type: 'rename' | 'move' | 'copy'"""
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO file_batches (batch_id, action_type, operations_json) VALUES (?, ?, ?)",
                (batch_id, action_type, json.dumps(operations, ensure_ascii=False)),
            )

    def pop_last_file_batch(self) -> tuple[str, list[tuple[str, str]]] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT batch_id, action_type, operations_json FROM file_batches ORDER BY rowid DESC LIMIT 1"
            ).fetchone()
            if not row:
                return None
            conn.execute("DELETE FROM file_batches WHERE batch_id = ?", (row["batch_id"],))
            ops = [tuple(pair) for pair in json.loads(row["operations_json"])]
            return row["action_type"], ops

    def prune_missing_files(self, valid_paths: set[str]) -> int:
        with self._connect() as conn:
            rows = conn.execute("SELECT path FROM files").fetchall()
            to_delete = [(r["path"],) for r in rows if r["path"] not in valid_paths]
            if to_delete:
                conn.executemany("DELETE FROM files WHERE path = ?", to_delete)
            return len(to_delete)
