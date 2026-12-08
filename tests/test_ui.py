from pathlib import Path

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QMessageBox

from photo_organizer.core.scanner import PhotoScanner
from photo_organizer.ui import main_window


def test_window_scan_map_refresh_and_trash(qtbot, monkeypatch, tmp_path: Path, sample_photo_dir):
    QStandardPaths.setTestModeEnabled(True)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(main_window, "default_db_path", lambda: tmp_path / "ui.db")
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Yes)
    monkeypatch.setattr(main_window, "send2trash", lambda path: Path(path).unlink())

    window = main_window.MainWindow()
    qtbot.addWidget(window)
    assert window.windowTitle().startswith("PhotoOrganizer v")

    scanner: PhotoScanner = window.scanner
    window._on_scan_finished(scanner.scan_folder(str(sample_photo_dir)))
    window._refresh_map()
    window._auto_check_duplicates(window.exact_tree)
    window._trash_checked_items(window.exact_tree)

    assert len(window.scan_results["all_records"]) == 4
    assert window.exact_tree.topLevelItemCount() == 0
    window._preview_rename()
