"""Shared no-overwrite file operations for renaming, organizing and undo."""

import filecmp
import logging
import os
import re
import shutil
from collections import defaultdict
from pathlib import Path

from photo_organizer.core.hasher import SUPPORTED_EXTENSIONS
from photo_organizer.utils.win_paths import to_extended_path

logger = logging.getLogger(__name__)

_INVALID_NAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')


def sanitize_filename(name: str, fallback: str = "IMG") -> str:
    return _INVALID_NAME_CHARS.sub("_", name).strip(" .") or fallback


def _exists(path: Path) -> bool:
    return os.path.exists(to_extended_path(path))


def _is_same_entry(a: Path, b: Path) -> bool:
    """True for two spellings of one file on a case-insensitive filesystem."""
    if str(a).lower() != str(b).lower():
        return False
    try:
        return os.path.samefile(to_extended_path(a), to_extended_path(b))
    except OSError:
        return False


def is_free(src: Path, dst: Path) -> bool:
    return not _exists(dst) or _is_same_entry(src, dst)


def _stem_of(name: str) -> str | None:
    """Shared stem of a photo or XMP sidecar; None for other files."""
    path = Path(name)
    if path.suffix.lower() == ".xmp":
        inner = Path(path.stem)
        return (inner.stem if inner.suffix.lower() in SUPPORTED_EXTENSIONS else path.stem).lower()
    if path.suffix.lower() in SUPPORTED_EXTENSIONS:
        return path.stem.lower()
    return None


def _sidecar_pairs(src: Path, dst: Path) -> list[tuple[Path, Path, bool]]:
    """(source, target, can_be_shared): Adobe `name.xmp` and Darktable `name.ext.xmp`."""
    return [
        (src.with_suffix(".xmp"), dst.with_suffix(".xmp"), True),
        (src.with_name(src.name + ".xmp"), dst.with_name(dst.name + ".xmp"), False),
    ]


def group_by_stem(records: list[dict]) -> list[list[dict]]:
    """Group same-named files of a folder, e.g. a RAW+JPG pair."""
    groups: dict[tuple[str, str], list[dict]] = {}
    for rec in records:
        path = Path(rec["path"])
        groups.setdefault((str(path.parent), path.stem.lower()), []).append(rec)

    result = []
    for members in groups.values():
        suffixes = {Path(r["path"]).suffix.lower() for r in members}
        if len(suffixes) == len(members):
            result.append(members)
        else:
            result.extend([r] for r in members)
    return result


class TargetPlanner:
    """Find a common stem for a file group that collides with no existing file."""

    def __init__(self):
        self._reserved: set[tuple[str, str]] = set()
        self._listings: dict[str, dict[str, list[Path]]] = {}

    def _existing(self, directory: Path, stem: str) -> list[Path]:
        key = str(directory)
        if key not in self._listings:
            listing = defaultdict(list)
            try:
                with os.scandir(to_extended_path(directory)) as entries:
                    for entry in entries:
                        found = _stem_of(entry.name)
                        if found is not None:
                            listing[found].append(directory / entry.name)
            except OSError as exc:
                logger.debug(
                    "Directory %s not scanned (does not exist yet or unreadable): %s",
                    directory,
                    exc,
                )
            self._listings[key] = listing
        return self._listings[key].get(stem.lower(), [])

    def place(
        self,
        sources: list[Path],
        dest_dirs: list[Path],
        base: str,
        suffixes: list[str],
        digits: int = 3,
    ) -> list[Path]:
        own = [p for src in sources for p in (src, *(s for s, _, _ in _sidecar_pairs(src, src)))]
        counter = 0
        while True:
            stem = base if counter == 0 else f"{base}_{counter:0{digits}d}"
            targets = [d / f"{stem}{s}" for d, s in zip(dest_dirs, suffixes, strict=True)]
            keys = {(str(d).lower(), stem.lower()) for d in dest_dirs}
            unchanged = all(str(s) == str(t) for s, t in zip(sources, targets, strict=True))
            if not keys & self._reserved and (
                unchanged
                or all(
                    found in own or any(_is_same_entry(found, o) for o in own)
                    for d in dest_dirs
                    for found in self._existing(d, stem)
                )
            ):
                self._reserved |= keys
                return targets
            counter += 1


def transfer(src: str, dst: str, mode: str, completed: list[tuple]) -> None:
    """
    Move or copy a photo and its sidecars without overwriting anything.
    Each step is appended to `completed` so that partial failures can still be undone.
    """
    src_path, dst_path = Path(src), Path(dst)
    if not is_free(src_path, dst_path):
        raise FileExistsError(f"Target already exists: {dst_path}")

    sidecars = [
        (s, d, shared)
        for s, d, shared in _sidecar_pairs(src_path, dst_path)
        if _exists(s) and str(s) != str(d)
    ]
    for s, d, _ in sidecars:
        if not is_free(s, d) and not filecmp.cmp(
            to_extended_path(s), to_extended_path(d), shallow=False
        ):
            raise FileExistsError(f"A different sidecar exists at the target: {d}")

    def _do(source: Path, target: Path, kind: str) -> None:
        action = shutil.copy2 if kind == "copy" else shutil.move
        action(to_extended_path(source), to_extended_path(target))
        completed.append((str(source), str(target)) + (() if kind == mode else (kind,)))

    _do(src_path, dst_path, mode)

    for s, d, shared in sidecars:
        # Copy a shared sidecar while another photo with the same stem stays behind.
        still_needed = shared and any(
            p.suffix.lower() in SUPPORTED_EXTENSIONS
            and p.stem.lower() == src_path.stem.lower()
            and p.name != src_path.name
            and src_path.parent / p.name != dst_path
            for p in map(Path, os.listdir(to_extended_path(src_path.parent)))
        )
        if is_free(s, d):
            _do(s, d, "copy" if mode == "copy" or still_needed else mode)
        elif mode != "copy" and not still_needed:
            os.remove(to_extended_path(s))
            completed.append((str(s), str(d), "merge"))
