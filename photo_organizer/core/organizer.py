import logging
import os
import shutil
import uuid
from datetime import datetime
from pathlib import Path

from photo_organizer.core.database import CacheDatabase
from photo_organizer.core.fileops import TargetPlanner, group_by_stem, transfer
from photo_organizer.utils.win_paths import to_extended_path

logger = logging.getLogger(__name__)

FOLDER_SCHEMES = {
    "YYYY/MM": "{year}/{month}",
    "YYYY/MM/DD": "{year}/{month}/{day}",
    "YYYY/YYYY-MM-DD": "{year}/{year}-{month}-{day}",
    "YYYY/Country/City": "{year}/{country}/{city}",
    "Country/City/YYYY-MM": "{country}/{city}/{year}-{month}",
    "YYYY/CameraModel": "{year}/{camera}",
    "YYYY/MM/RAW_vs_JPG": "{year}/{month}/{type}",
}


class DirectoryOrganizer:
    """
    Moves or copies photos into a folder tree based on EXIF date, GPS location
    ({country}/{city}) and camera/format.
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
        planner = TargetPlanner()
        plan = []

        for members in group_by_stem(records):
            members.sort(key=lambda r: (not r.get("exif_date"), r["path"]))
            rec = members[0]
            date_str = rec.get("exif_date") or datetime.fromtimestamp(rec["mtime"]).strftime(
                "%Y-%m-%d_%H-%M-%S"
            )
            sources = [Path(r["path"]) for r in members]
            dest_dirs = []
            for member in members:
                rel_folder = (
                    scheme_template.replace("{year}", date_str[0:4])
                    .replace("{month}", date_str[5:7])
                    .replace("{day}", date_str[8:10])
                    .replace("{camera}", rec.get("camera_model") or "UnknownCamera")
                    .replace("{country}", rec.get("country") or "UnknownCountry")
                    .replace("{city}", rec.get("city") or "UnknownCity")
                    .replace("{type}", "RAW" if member.get("is_raw") else "Standard")
                )
                dest_dirs.append(root_path / Path(rel_folder))

            targets = planner.place(
                sources, dest_dirs, sources[0].stem, [p.suffix for p in sources]
            )
            plan.extend(
                (str(s), str(t)) for s, t in zip(sources, targets, strict=True) if str(s) != str(t)
            )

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
                os.makedirs(to_extended_path(Path(dst_p).parent), exist_ok=True)
                if mode != "copy":
                    source_dirs.add(Path(src_p).parent)
                transfer(src_p, dst_p, mode, completed)
            except (OSError, shutil.Error) as e:
                errors.append(f"{Path(src_p).name} -> {e}")

        if mode == "move" and remove_empty_dirs:
            for d in sorted(source_dirs, key=lambda p: len(str(p)), reverse=True):
                try:
                    ext_d = to_extended_path(d)
                    if os.path.isdir(ext_d) and not os.listdir(ext_d):
                        os.rmdir(ext_d)
                except OSError as exc:
                    logger.debug("Could not remove directory %s: %s", d, exc)

        if completed:
            batch_id = str(uuid.uuid4())
            self.db.save_file_batch(batch_id, mode, completed)

        return len(completed), errors
