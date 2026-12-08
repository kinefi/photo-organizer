from pathlib import Path

from PIL import Image

from photo_organizer.core.database import CacheDatabase
from photo_organizer.core.hasher import extract_image_features
from photo_organizer.core.hooks import HookManager
from photo_organizer.core.organizer import DirectoryOrganizer
from photo_organizer.core.renamer import BatchRenamer
from photo_organizer.core.scanner import PhotoScanner
from photo_organizer.core.xmp_sidecar import read_xmp_sidecar, write_xmp_sidecar

DATE = "2026-01-02_03-04-05"


def _record(path: Path, **extra) -> dict:
    return {"path": str(path), "mtime": 0.0, "exif_date": DATE, **extra}


def _snapshot(root: Path) -> dict:
    return {
        p.relative_to(root).as_posix(): p.read_text()
        for p in root.rglob("*")
        if p.is_file() and p.suffix != ".db"
    }


def _files(tmp_path: Path, **contents: str) -> Path:
    root = tmp_path / "files"
    root.mkdir()
    for name, text in contents.items():
        (root / name.replace("__", ".")).write_text(text)
    return root


def test_rename_never_overwrites_case_variant(temp_db: CacheDatabase, tmp_path: Path):
    root = _files(tmp_path, a__JPG="upper")
    lower = root / "a.jpg"
    if lower.exists():  # case-insensitive filesystem: the two cannot coexist
        return
    lower.write_text("lower")
    renamer = BatchRenamer(temp_db)
    renamer.execute_rename(renamer.generate_preview([_record(root / "a.JPG")], pattern="{orig}"))
    assert sorted(_snapshot(root).values()) == ["lower", "upper"]


def test_execute_refuses_to_overwrite_after_preview(temp_db: CacheDatabase, tmp_path: Path):
    root = _files(tmp_path, a__jpg="source")
    renamer = BatchRenamer(temp_db)
    plan = renamer.generate_preview([_record(root / "a.jpg")], pattern="new")
    (root / "new.jpg").write_text("appeared later")
    count, errors = renamer.execute_rename(plan)
    assert count == 0 and errors
    assert _snapshot(root) == {"a.jpg": "source", "new.jpg": "appeared later"}


def test_pair_with_shared_sidecar_renames_and_undoes(temp_db: CacheDatabase, tmp_path: Path):
    root = _files(tmp_path, a__jpg="jpg", a__cr2="raw", a__xmp="meta")
    before = _snapshot(root)
    renamer = BatchRenamer(temp_db)
    plan = renamer.generate_preview(
        [_record(root / "a.jpg"), _record(root / "a.cr2")], pattern="{prefix}_{seq}"
    )
    _, errors = renamer.execute_rename(plan)
    assert errors == []
    assert _snapshot(root) == {"IMG_001.jpg": "jpg", "IMG_001.cr2": "raw", "IMG_001.xmp": "meta"}
    _, errors = renamer.undo_last_batch()
    assert errors == []
    assert _snapshot(root) == before


def test_pair_split_by_type_keeps_sidecar_for_both(temp_db: CacheDatabase, tmp_path: Path):
    root = _files(tmp_path, a__jpg="jpg", a__cr2="raw", a__xmp="meta")
    before = _snapshot(root)
    organizer = DirectoryOrganizer(temp_db)
    plan = organizer.generate_plan(
        [_record(root / "a.jpg"), _record(root / "a.cr2", is_raw=1)], str(root), "{type}"
    )
    _, errors = organizer.execute_plan(plan)
    assert errors == []
    assert _snapshot(root) == {
        "Standard/a.jpg": "jpg",
        "Standard/a.xmp": "meta",
        "RAW/a.cr2": "raw",
        "RAW/a.xmp": "meta",
    }
    _, errors = BatchRenamer(temp_db).undo_last_batch()
    assert errors == []
    assert _snapshot(root) == before


def test_organize_does_not_overwrite_foreign_sidecar(temp_db: CacheDatabase, tmp_path: Path):
    root = _files(tmp_path, c__jpg="image", c__xmp="mine")
    (root / "out").mkdir()
    (root / "out" / "c.xmp").write_text("theirs")
    organizer = DirectoryOrganizer(temp_db)
    _, errors = organizer.execute_plan(
        organizer.generate_plan([_record(root / "c.jpg")], str(root / "out"), "")
    )
    assert errors == []
    assert _snapshot(root) == {
        "out/c.xmp": "theirs",
        "out/c_001.jpg": "image",
        "out/c_001.xmp": "mine",
    }


def test_xmp_update_preserves_unrelated_content(tmp_path: Path):
    (tmp_path / "b.xmp").write_text(
        '<x:xmpmeta xmlns:x="adobe:ns:meta/">'
        '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        '<rdf:Description rdf:about="" xmlns:xmp="http://ns.adobe.com/xap/1.0/" '
        'xmlns:crs="http://ns.adobe.com/camera-raw-settings/1.0/" '
        'crs:Exposure2012="+1.5" xmp:Label="Green">'
        "<xmp:Rating>4</xmp:Rating></rdf:Description></rdf:RDF></x:xmpmeta>"
    )
    photo = tmp_path / "b.cr2"
    assert read_xmp_sidecar(photo)["rating"] == 4
    write_xmp_sidecar(photo, tags=["One"])
    assert read_xmp_sidecar(photo) == {"rating": 4, "label": "Green", "tags": ["One"]}
    write_xmp_sidecar(photo, rating=2, label="")
    assert read_xmp_sidecar(photo) == {"rating": 2, "label": "", "tags": ["One"]}
    assert 'crs:Exposure2012="+1.5"' in (tmp_path / "b.xmp").read_text()


def test_changed_file_drops_stale_hashes(temp_db: CacheDatabase):
    temp_db.upsert_file("x", 10, 1.0, full_hash="old")
    temp_db.upsert_file("x", 10, 2.0, dhash="new")
    assert temp_db.get_cached_file("x", 10, 2.0)["full_hash"] is None


def test_capture_date_comes_from_exif_sub_ifd(tmp_path: Path):
    exif = Image.Exif()
    exif[306] = "2020:01:01 00:00:00"
    exif[0x8769] = {36867: "2015:06:07 08:09:10"}
    photo = tmp_path / "d.jpg"
    Image.new("RGB", (32, 32)).save(photo, exif=exif.tobytes())
    assert extract_image_features(str(photo))["exif_date"] == "2015-06-07_08-09-10"


def test_post_scan_hooks_are_loaded_and_isolated(
    temp_db: CacheDatabase, sample_photo_dir: Path, tmp_path: Path
):
    plugins = tmp_path / "plugins"
    plugins.mkdir()
    (plugins / "count.py").write_text(
        "def post_scan(context):\n"
        "    total = context.result['total_scanned']\n"
        "    context.result['all_records'].clear()\n"
        "    return f'{total} seen'\n"
    )
    (plugins / "boom.py").write_text("def post_scan(context):\n    raise RuntimeError('bad')\n")
    (plugins / "broken.py").write_text("this is not python")
    hooks = HookManager()
    hooks.load_directory(plugins)

    result = PhotoScanner(temp_db, hooks).scan_folder(str(sample_photo_dir))

    assert result["plugin_messages"] == ["count: 5 seen"]
    assert len(result["all_records"]) == 5
    assert any(e.startswith("boom: RuntimeError") for e in result["plugin_errors"])
    assert any(e.startswith("broken.py") for e in result["plugin_errors"])
