import os
import uuid
from datetime import datetime
from pathlib import Path

from photo_organizer_pro.core.database import CacheDatabase
from photo_organizer_pro.utils.win_paths import to_extended_path


class BatchRenamer:
    """
    EXIF tarihine veya özel şablona göre çakışmasız (atomik sayaçlı) yeniden adlandırma motoru.
    Dry-Run önizlemesi ve SQLite destekli tek tıkla Geri Al (Undo) sunar.
    """

    def __init__(self, db: CacheDatabase):
        self.db = db

    def generate_preview(
        self,
        records: list[dict],
        pattern: str = "{date}_{prefix}_{seq}",
        prefix: str = "IMG",
        seq_digits: int = 3,
    ) -> list[tuple[str, str]]:
        reserved_paths = set()
        plan = []

        sorted_recs = sorted(
            records,
            key=lambda r: (
                r.get("exif_date")
                or datetime.fromtimestamp(r["mtime"]).strftime("%Y-%m-%d_%H-%M-%S"),
                r["path"],
            ),
        )

        for idx, rec in enumerate(sorted_recs, start=1):
            old_path = Path(rec["path"])
            parent = old_path.parent
            ext = old_path.suffix.lower()

            date_str = rec.get("exif_date") or datetime.fromtimestamp(rec["mtime"]).strftime(
                "%Y-%m-%d_%H-%M-%S"
            )
            cam_str = rec.get("camera_model") or "Camera"
            seq_str = str(idx).zfill(seq_digits)

            base_name = (
                pattern.replace("{date}", date_str)
                .replace("{prefix}", prefix)
                .replace("{seq}", seq_str)
                .replace("{orig}", old_path.stem)
                .replace("{camera}", cam_str)
            )

            candidate = parent / f"{base_name}{ext}"
            counter = 1
            while str(candidate).lower() != str(old_path).lower() and (
                str(candidate).lower() in reserved_paths
                or os.path.exists(to_extended_path(candidate))
            ):
                candidate = parent / f"{base_name}_{str(counter).zfill(seq_digits)}{ext}"
                counter += 1

            reserved_paths.add(str(candidate).lower())
            if str(candidate) != str(old_path):
                plan.append((str(old_path), str(candidate)))

        return plan

    def execute_rename(self, plan: list[tuple[str, str]]) -> tuple[int, list[str]]:
        completed = []
        errors = []

        for old_p, new_p in plan:
            try:
                os.rename(to_extended_path(old_p), to_extended_path(new_p))
                completed.append((old_p, new_p))
            except Exception as e:
                errors.append(f"{Path(old_p).name} -> {e}")

        if completed:
            batch_id = str(uuid.uuid4())
            self.db.save_file_batch(batch_id, "rename", completed)

        return len(completed), errors

    def undo_last_batch(self) -> tuple[int, list[str]]:
        popped = self.db.pop_last_file_batch()
        if not popped:
            return 0, ["Geri alınacak bir işlem geçmişi bulunamadı."]

        action_type, last_ops = popped
        reverted = 0
        errors = []

        for src_p, dst_p in reversed(last_ops):
            try:
                if action_type == "copy":
                    if os.path.exists(to_extended_path(dst_p)):
                        os.remove(to_extended_path(dst_p))
                        reverted += 1
                else:
                    if os.path.exists(to_extended_path(dst_p)):
                        os.makedirs(to_extended_path(Path(src_p).parent), exist_ok=True)
                        os.rename(to_extended_path(dst_p), to_extended_path(src_p))
                        reverted += 1
            except Exception as e:
                errors.append(f"{Path(dst_p).name} -> {e}")

        return reverted, errors
