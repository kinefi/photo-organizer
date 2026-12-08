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
        pattern: str = "{date}_{seq}",
        prefix: str = "IMG",
        seq_digits: int = 3,
    ) -> list[tuple[str, str]]:
        reserved_paths = set()
        plan = []

        sorted_recs = sorted(
            records,
            key=lambda r: (
                r.get("exif_date") or datetime.fromtimestamp(r["mtime"]).strftime("%Y-%m-%d_%H-%M-%S"),
                r["path"],
            ),
        )

        for idx, rec in enumerate(sorted_recs, start=1):
            old_path = Path(rec["path"])
            parent = old_path.parent
            ext = old_path.suffix.lower()

            date_str = rec.get("exif_date") or datetime.fromtimestamp(rec["mtime"]).strftime("%Y-%m-%d_%H-%M-%S")
            seq_str = str(idx).zfill(seq_digits)

            base_name = (
                pattern.replace("{date}", date_str)
                .replace("{prefix}", prefix)
                .replace("{seq}", seq_str)
                .replace("{orig}", old_path.stem)
            )

            candidate = parent / f"{base_name}{ext}"
            counter = 1
            while (
                str(candidate).lower() != str(old_path).lower()
                and (
                    str(candidate).lower() in reserved_paths
                    or os.path.exists(to_extended_path(candidate))
                )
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
            self.db.save_rename_batch(batch_id, completed)

        return len(completed), errors

    def undo_last_batch(self) -> tuple[int, list[str]]:
        last_ops = self.db.pop_last_rename_batch()
        if not last_ops:
            return 0, ["Geri alınacak bir işlem geçmişi bulunamadı."]

        reverted = 0
        errors = []
        for old_p, new_p in reversed(last_ops):
            try:
                if os.path.exists(to_extended_path(new_p)):
                    os.rename(to_extended_path(new_p), to_extended_path(old_p))
                    reverted += 1
            except Exception as e:
                errors.append(f"{Path(new_p).name} -> {e}")

        return reverted, errors
