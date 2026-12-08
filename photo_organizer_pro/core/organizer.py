import os
import shutil
import uuid
from datetime import datetime
from pathlib import Path

from photo_organizer_pro.core.database import CacheDatabase
from photo_organizer_pro.utils.win_paths import to_extended_path

FOLDER_SCHEMES = {
    "YYYY/MM": "{year}/{month}",
    "YYYY/MM/DD": "{year}/{month}/{day}",
    "YYYY/YYYY-MM-DD": "{year}/{year}-{month}-{day}",
    "YYYY/CameraModel": "{year}/{camera}",
    "YYYY/MM/RAW_vs_JPG": "{year}/{month}/{type}",
}


class DirectoryOrganizer:
    """
    Fotoğrafları EXIF tarihine ve kamera/format bilgisine göre
    klasör ağacına (YYYY/MM vb.) taşıyan veya kopyalayan düzenleyici.
    """

    def __init__(self, db: CacheDatabase):
        self.db = db

    def generate_plan(
        self,
        records: list[dict],
        target_root: str,
        scheme_template: str = "{year}/{month}",
    ) -> list[tuple[str, str]]:
        root_path = Path(target_root).resolve()
        reserved = set()
        plan = []

        for rec in records:
            old_path = Path(rec["path"])
            date_str = rec.get("exif_date") or datetime.fromtimestamp(rec["mtime"]).strftime(
                "%Y-%m-%d_%H-%M-%S"
            )
            year = date_str[0:4]
            month = date_str[5:7]
            day = date_str[8:10]
            camera = rec.get("camera_model") or "UnknownCamera"
            media_type = "RAW" if rec.get("is_raw") else "Standard"

            rel_folder = (
                scheme_template.replace("{year}", year)
                .replace("{month}", month)
                .replace("{day}", day)
                .replace("{camera}", camera)
                .replace("{type}", media_type)
            )

            dest_dir = root_path / Path(rel_folder)
            candidate = dest_dir / old_path.name
            counter = 1

            while str(candidate).lower() != str(old_path).lower() and (
                str(candidate).lower() in reserved
                or os.path.exists(to_extended_path(candidate))
            ):
                candidate = dest_dir / f"{old_path.stem}_{counter:03d}{old_path.suffix}"
                counter += 1

            reserved.add(str(candidate).lower())
            if str(candidate) != str(old_path):
                plan.append((str(old_path), str(candidate)))

        return plan

    def execute_plan(
        self,
        plan: list[tuple[str, str]],
        mode: str = "move",
        remove_empty_dirs: bool = True,
    ) -> tuple[int, list[str]]:
        completed = []
        errors = []
        source_dirs = set()

        for src_p, dst_p in plan:
            try:
                dst_dir = Path(dst_p).parent
                os.makedirs(to_extended_path(dst_dir), exist_ok=True)
                if mode == "copy":
                    shutil.copy2(to_extended_path(src_p), to_extended_path(dst_p))
                else:
                    source_dirs.add(Path(src_p).parent)
                    shutil.move(to_extended_path(src_p), to_extended_path(dst_p))
                completed.append((src_p, dst_p))
            except Exception as e:
                errors.append(f"{Path(src_p).name} -> {e}")

        if mode == "move" and remove_empty_dirs:
            for d in sorted(source_dirs, key=lambda p: len(str(p)), reverse=True):
                try:
                    ext_d = to_extended_path(d)
                    if os.path.isdir(ext_d) and not os.listdir(ext_d):
                        os.rmdir(ext_d)
                except Exception:
                    pass

        if completed:
            batch_id = str(uuid.uuid4())
            self.db.save_file_batch(batch_id, mode, completed)

        return len(completed), errors
