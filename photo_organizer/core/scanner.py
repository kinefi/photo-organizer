import os
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path

import imagehash
import numpy as np

from photo_organizer.core.ai_similarity import ClipFaissEngine
from photo_organizer.core.database import CacheDatabase
from photo_organizer.core.hasher import (
    SUPPORTED_EXTENSIONS,
    compute_hashes,
    extract_image_features,
)
from photo_organizer.core.hooks import HookManager
from photo_organizer.core.xmp_sidecar import read_xmp_sidecar
from photo_organizer.utils.win_paths import from_extended_path, to_extended_path


class PhotoScanner:
    """
    Orchestrates folder scanning, SQLite caching, exact-duplicate, blur and similarity analysis.
    """

    def __init__(self, db: CacheDatabase, hooks: HookManager | None = None):
        self.db = db
        self.hooks = hooks or HookManager()
        self.ai_engine = ClipFaissEngine()
        self._cancel_requested = False

    def cancel(self) -> None:
        self._cancel_requested = True

    def _scandir_recursive(self, folder: str):
        stack = [to_extended_path(folder)]
        while stack:
            if self._cancel_requested:
                return
            current_dir = stack.pop()
            try:
                with os.scandir(current_dir) as it:
                    for entry in it:
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(entry.path)
                        elif entry.is_file(follow_symlinks=False):
                            ext = Path(entry.name).suffix.lower()
                            if ext in SUPPORTED_EXTENSIONS:
                                yield entry
            except OSError:
                continue

    def scan_folder(
        self,
        folder: str,
        similarity_threshold: int = 6,
        use_ai: bool = False,
        ai_threshold: float = 0.92,
        blur_threshold: float = 45.0,
        progress_cb: Callable[[int, int, str], None] | None = None,
    ) -> dict:
        self._cancel_requested = False
        entries = list(self._scandir_recursive(folder))
        total = len(entries)

        size_groups = defaultdict(list)
        all_records = {}
        skipped = []

        for idx, entry in enumerate(entries, start=1):
            if self._cancel_requested:
                return {"cancelled": True}

            try:
                stat = entry.stat()
            except OSError as e:
                skipped.append(f"{entry.name}: {e}")
                continue
            clean_path = from_extended_path(entry.path)
            ext_path = entry.path

            if progress_cb and (idx % 10 == 0 or idx == total):
                progress_cb(idx, total, f"Indexing: {Path(clean_path).name}")

            cached = self.db.get_cached_file(clean_path, stat.st_size, stat.st_mtime)
            if (
                cached
                and cached.get("dhash") is not None
                and cached.get("blur_score") is not None
                and cached.get("country") is not None
            ):
                record = cached
                self._refresh_xmp(record, ext_path)
            else:
                feats = extract_image_features(ext_path)
                self.db.upsert_file(
                    path=clean_path,
                    size=stat.st_size,
                    mtime=stat.st_mtime,
                    dhash=feats["dhash"],
                    phash=feats["phash"],
                    exif_date=feats["exif_date"],
                    camera_model=feats["camera_model"],
                    width=feats["width"],
                    height=feats["height"],
                    blur_score=feats["blur_score"],
                    is_raw=feats["is_raw"],
                    latitude=feats["latitude"],
                    longitude=feats["longitude"],
                    country=feats["country"],
                    city=feats["city"],
                    xmp_rating=feats["xmp_rating"],
                    xmp_label=feats["xmp_label"],
                    xmp_tags=feats["xmp_tags"],
                )
                record = self.db.get_cached_file(clean_path, stat.st_size, stat.st_mtime)

            if record:
                all_records[clean_path] = record
                size_groups[stat.st_size].append(record)

        exact_groups = defaultdict(list)
        representative_records = []

        for _size, recs in size_groups.items():
            if len(recs) == 1:
                representative_records.append(recs[0])
                continue

            partial_groups = defaultdict(list)
            for r in recs:
                p_hash = r.get("partial_hash")
                f_hash = r.get("full_hash")
                if not p_hash or not f_hash:
                    if self._cancel_requested:
                        return {"cancelled": True}
                    try:
                        p_hash, f_hash = compute_hashes(to_extended_path(r["path"]))
                    except OSError as e:
                        skipped.append(f"{r['path']}: {e}")
                        continue
                    self.db.upsert_file(
                        path=r["path"],
                        size=r["size"],
                        mtime=r["mtime"],
                        partial_hash=p_hash,
                        full_hash=f_hash,
                    )
                    r["partial_hash"] = p_hash
                    r["full_hash"] = f_hash
                partial_groups[p_hash].append(r)

            for _p_hash, p_recs in partial_groups.items():
                if len(p_recs) == 1:
                    representative_records.append(p_recs[0])
                else:
                    by_full = defaultdict(list)
                    for r in p_recs:
                        by_full[r["full_hash"]].append(r)
                    for f_hash, f_recs in by_full.items():
                        representative_records.append(f_recs[0])
                        if len(f_recs) > 1:
                            exact_groups[f_hash].extend(f_recs)

        similar_groups = []
        if use_ai and self.ai_engine.available:
            ai_items = []
            for idx, r in enumerate(representative_records, start=1):
                if progress_cb and idx % 5 == 0:
                    progress_cb(idx, len(representative_records), "Computing AI CLIP embeddings...")
                if self._cancel_requested:
                    return {"cancelled": True}
                emb_blob = r.get("clip_embedding")
                if emb_blob:
                    emb = np.frombuffer(emb_blob, dtype=np.float32)
                else:
                    emb = self.ai_engine.compute_embedding(to_extended_path(r["path"]))
                    if emb is not None:
                        self.db.upsert_file(
                            path=r["path"],
                            size=r["size"],
                            mtime=r["mtime"],
                            clip_embedding=emb,
                        )
                if emb is not None:
                    ai_items.append((r["path"], emb))

            raw_ai_groups = self.ai_engine.find_similar_groups(
                ai_items, cosine_threshold=ai_threshold
            )
            for g in raw_ai_groups:
                similar_groups.append([all_records[p] for p in g])
        else:
            hash_items = []
            for r in representative_records:
                if r.get("dhash") and r.get("phash"):
                    hash_items.append(
                        (r, imagehash.hex_to_hash(r["dhash"]), imagehash.hex_to_hash(r["phash"]))
                    )

            visited = set()
            for i in range(len(hash_items)):
                if self._cancel_requested:
                    return {"cancelled": True}
                if i in visited:
                    continue
                base_rec, base_d, base_p = hash_items[i]
                group = [base_rec]
                for j in range(i + 1, len(hash_items)):
                    if j in visited:
                        continue
                    cand_rec, cand_d, cand_p = hash_items[j]
                    dist = min(base_d - cand_d, base_p - cand_p)
                    if dist <= similarity_threshold:
                        group.append(cand_rec)
                        visited.add(j)
                if len(group) > 1:
                    similar_groups.append(group)

        blurry_records = [
            r
            for r in all_records.values()
            if (r.get("blur_score") or 0.0) > 0.0 and (r.get("blur_score") or 0.0) < blur_threshold
        ]
        blurry_records.sort(key=lambda r: r.get("blur_score") or 0.0)

        result = {
            "cancelled": False,
            "skipped": skipped,
            "total_scanned": total,
            "all_records": list(all_records.values()),
            "exact_duplicates": list(exact_groups.values()),
            "similar_groups": similar_groups,
            "blurry_records": blurry_records,
        }
        if self._cancel_requested:
            return {"cancelled": True}
        result["plugin_messages"], result["plugin_errors"] = self.hooks.run(folder, result)
        return result

    def _refresh_xmp(self, record: dict, path: str) -> None:
        """Sidecars can change without the image changing, so never trust the cache for them."""
        meta = read_xmp_sidecar(path)
        current = {
            "xmp_rating": meta["rating"],
            "xmp_label": meta["label"],
            "xmp_tags": ",".join(meta["tags"]),
        }
        if any(record.get(key) != value for key, value in current.items()):
            record.update(current)
            self.db.upsert_file(
                path=record["path"], size=record["size"], mtime=record["mtime"], **current
            )
