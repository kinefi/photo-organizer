import os
import shutil
import uuid
from datetime import datetime
from pathlib import Path

from photo_organizer.core.database import CacheDatabase
from photo_organizer.core.fileops import (
    TargetPlanner,
    group_by_stem,
    is_free,
    sanitize_filename,
    transfer,
)
from photo_organizer.utils.win_paths import to_extended_path


class BatchRenamer:
    """
    Collision-free renaming by EXIF date, location or a custom pattern.
    Matching .xmp sidecars move with their photos and are restored by Undo.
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
        def _date(rec: dict) -> str:
            return rec.get("exif_date") or datetime.fromtimestamp(rec["mtime"]).strftime(
                "%Y-%m-%d_%H-%M-%S"
            )

        planner = TargetPlanner()
        plan = []

        # Same-named pairs such as RAW+JPG get the same new name so a shared .xmp stays valid.
        groups = group_by_stem(records)
        for members in groups:
            members.sort(key=lambda r: (not r.get("exif_date"), r["path"]))
        groups.sort(key=lambda m: (_date(m[0]), m[0]["path"]))

        for idx, members in enumerate(groups, start=1):
            rec = members[0]
            sources = [Path(r["path"]) for r in members]

            base_name = (
                pattern.replace("{date}", _date(rec))
                .replace("{prefix}", prefix)
                .replace("{seq}", str(idx).zfill(seq_digits))
                .replace("{orig}", sources[0].stem)
                .replace("{camera}", rec.get("camera_model") or "Camera")
                .replace("{country}", rec.get("country") or "UnknownCountry")
                .replace("{city}", rec.get("city") or "UnknownCity")
            )

            targets = planner.place(
                sources,
                [p.parent for p in sources],
                sanitize_filename(base_name),
                [p.suffix.lower() for p in sources],
                seq_digits,
            )
            plan.extend(
                (str(s), str(t)) for s, t in zip(sources, targets, strict=True) if str(s) != str(t)
            )

        return plan

    def execute_rename(self, plan: list[tuple[str, str]]) -> tuple[int, list[str]]:
        completed = []
        errors = []

        for old_p, new_p in plan:
            try:
                transfer(old_p, new_p, "rename", completed)
            except Exception as e:
                errors.append(f"{Path(old_p).name} -> {e}")

        if completed:
            batch_id = str(uuid.uuid4())
            self.db.save_file_batch(batch_id, "rename", completed)

        return len(completed), errors

    def undo_last_batch(self) -> tuple[int, list[str]]:
        popped = self.db.pop_last_file_batch()
        if not popped:
            return 0, ["There is no operation to undo."]

        action_type, last_ops = popped
        reverted = 0
        errors = []
        retry = []

        for op in reversed(last_ops):
            src_p, dst_p = Path(op[0]), Path(op[1])
            kind = op[2] if len(op) > 2 else action_type
            if not os.path.exists(to_extended_path(dst_p)):
                errors.append(f"{dst_p.name} -> file is no longer there")
                continue
            try:
                if kind == "copy":
                    # If the source is gone, the copy is the only one left; keep it.
                    if not os.path.exists(to_extended_path(src_p)):
                        raise FileNotFoundError(f"source is missing, copy kept: {src_p}")
                    os.remove(to_extended_path(dst_p))
                else:
                    if not is_free(dst_p, src_p):
                        raise FileExistsError(
                            f"another file exists at the original location: {src_p}"
                        )
                    os.makedirs(to_extended_path(src_p.parent), exist_ok=True)
                    action = shutil.copy2 if kind == "merge" else shutil.move
                    action(to_extended_path(dst_p), to_extended_path(src_p))
                reverted += 1
            except Exception as e:
                errors.append(f"{dst_p.name} -> {e}")
                retry.append(op)

        if retry:
            self.db.save_file_batch(str(uuid.uuid4()), action_type, retry[::-1])

        return reverted, errors
