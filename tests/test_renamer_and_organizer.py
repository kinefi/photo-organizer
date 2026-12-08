from pathlib import Path
from photo_organizer_pro.core.database import CacheDatabase
from photo_organizer_pro.core.renamer import BatchRenamer
from photo_organizer_pro.core.organizer import DirectoryOrganizer


def test_batch_renamer_collision_and_undo(temp_db: CacheDatabase, tmp_path: Path):
    f1 = tmp_path / "DSC001.jpg"
    f2 = tmp_path / "DSC002.jpg"
    f1.write_bytes(b"photo1")
    f2.write_bytes(b"photo2")

    records = [
        {"path": str(f1), "mtime": 1700000000.0, "exif_date": "2026-08-15_12-00-00", "camera_model": "Sony_A7IV"},
        {"path": str(f2), "mtime": 1700000001.0, "exif_date": "2026-08-15_12-00-00", "camera_model": "Sony_A7IV"},
    ]

    renamer = BatchRenamer(temp_db)
    # Aynı EXIF saniyesinde seri çekim şablonu çakışmasız isim üretmeli
    plan = renamer.generate_preview(records, pattern="{date}_{camera}", seq_digits=3)
    assert len(plan) == 2
    assert plan[0][1] != plan[1][1]

    count, errors = renamer.execute_rename(plan)
    assert count == 2
    assert errors == []
    assert not f1.exists()
    assert Path(plan[0][1]).exists()
    assert Path(plan[1][1]).exists()

    # Undo geri alma
    reverted, undo_errors = renamer.undo_last_batch()
    assert reverted == 2
    assert undo_errors == []
    assert f1.exists()
    assert f2.exists()


def test_directory_organizer_move_and_undo(temp_db: CacheDatabase, tmp_path: Path):
    src_dir = tmp_path / "inbox"
    src_dir.mkdir()
    photo = src_dir / "holiday.jpg"
    photo.write_bytes(b"data")

    target_root = tmp_path / "archive"
    records = [
        {
            "path": str(photo),
            "mtime": 1700000000.0,
            "exif_date": "2026-07-21_09-15-00",
            "camera_model": "Nikon_Z8",
            "is_raw": 0,
        }
    ]

    organizer = DirectoryOrganizer(temp_db)
    plan = organizer.generate_plan(records, str(target_root), scheme_template="{year}/{month}")
    assert len(plan) == 1
    expected_dest = target_root / "2026" / "07" / "holiday.jpg"
    assert Path(plan[0][1]) == expected_dest

    moved, errors = organizer.execute_plan(plan, mode="move", remove_empty_dirs=True)
    assert moved == 1
    assert errors == []
    assert expected_dest.exists()
    assert not photo.exists()
    assert not src_dir.exists()  # Boş kalan kaynak klasör silinmiş olmalı

    # Renamer/Organizer ortak undo yığını ile geri alma
    renamer = BatchRenamer(temp_db)
    reverted, undo_errors = renamer.undo_last_batch()
    assert reverted == 1
    assert undo_errors == []
    assert photo.exists()
