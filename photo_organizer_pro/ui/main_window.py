import os
from pathlib import Path
from PySide6.QtCore import Qt, QThreadPool, QSize
from PySide6.QtGui import QPixmap, QImageReader
from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QLabel,
    QLineEdit,
    QFileDialog,
    QTabWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QSplitter,
    QProgressBar,
    QSpinBox,
    QCheckBox,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QMessageBox,
    QScrollArea,
    QFrame,
)
from send2trash import send2trash

from photo_organizer_pro.core.database import CacheDatabase
from photo_organizer_pro.core.scanner import PhotoScanner
from photo_organizer_pro.core.renamer import BatchRenamer
from photo_organizer_pro.core.ai_similarity import AI_AVAILABLE
from photo_organizer_pro.ui.workers import ScanWorker
from photo_organizer_pro.utils.win_paths import to_extended_path


def format_bytes(size: int) -> str:
    for unit in ["B", "KB", "MB", "GB"]:
        if size < 1024:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def load_pixmap_safe(filepath: str, max_size: int = 360) -> QPixmap:
    """Dosya kilitlemeden güvenli küçük resim (thumbnail) yükler."""
    reader = QImageReader(to_extended_path(filepath))
    reader.setAutoTransform(True)
    orig_size = reader.size()
    if orig_size.isValid():
        orig_size.scale(QSize(max_size, max_size), Qt.KeepAspectRatio)
        reader.setScaledSize(orig_size)
    image = reader.read()
    return QPixmap.fromImage(image) if not image.isNull() else QPixmap()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PhotoOrganizer Pro — Çift Bulucu & Akıllı Düzenleyici")
        self.resize(1280, 820)

        self.db = CacheDatabase()
        self.scanner = PhotoScanner(self.db)
        self.renamer = BatchRenamer(self.db)
        self.thread_pool = QThreadPool.globalInstance()

        self.scan_results = {}
        self.rename_plan = []

        self._setup_ui()

    def _setup_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)

        top_bar = QHBoxLayout()
        self.folder_input = QLineEdit()
        self.folder_input.setPlaceholderText("Taranacak fotoğraf klasörünü seçin...")
        btn_browse = QPushButton("Klasör Seç")
        btn_browse.clicked.connect(self._select_folder)

        self.threshold_spin = QSpinBox()
        self.threshold_spin.setRange(0, 20)
        self.threshold_spin.setValue(6)
        self.threshold_spin.setToolTip("Düşük değer = Daha katı benzerlik (0 = Birebir aynı hash, 5-8 = İdeal)")

        self.ai_checkbox = QCheckBox("AI CLIP/FAISS Kullan")
        self.ai_checkbox.setEnabled(AI_AVAILABLE)
        if not AI_AVAILABLE:
            self.ai_checkbox.setToolTip("sentence-transformers ve faiss-cpu yüklü değil.")

        self.btn_scan = QPushButton("Taramayı Başlat")
        self.btn_scan.setStyleSheet("font-weight: bold; padding: 6px 14px;")
        self.btn_scan.clicked.connect(self._start_scan)

        self.btn_cancel = QPushButton("Durdur")
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(self._cancel_scan)

        top_bar.addWidget(self.folder_input, stretch=3)
        top_bar.addWidget(btn_browse)
        top_bar.addWidget(QLabel("Benzerlik Eşiği:"))
        top_bar.addWidget(self.threshold_spin)
        top_bar.addWidget(self.ai_checkbox)
        top_bar.addWidget(self.btn_scan)
        top_bar.addWidget(self.btn_cancel)
        main_layout.addLayout(top_bar)

        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        main_layout.addWidget(self.progress_bar)

        self.tabs = QTabWidget()
        main_layout.addWidget(self.tabs)

        self._build_duplicates_tab()
        self._build_similar_tab()
        self._build_rename_tab()

        self.status_label = QLabel("Hazır.")
        self.statusBar().addWidget(self.status_label)

    def _build_duplicates_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)

        splitter = QSplitter(Qt.Horizontal)
        self.exact_tree = QTreeWidget()
        self.exact_tree.setHeaderLabels(["Grup / Dosya Adı", "Boyut", "Çözünürlük", "Tam Yol"])
        self.exact_tree.header().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.exact_tree.itemSelectionChanged.connect(
            lambda: self._update_comparison_view(self.exact_tree, self.exact_compare_layout)
        )

        compare_scroll = QScrollArea()
        compare_scroll.setWidgetResizable(True)
        compare_container = QWidget()
        self.exact_compare_layout = QHBoxLayout(compare_container)
        compare_scroll.setWidget(compare_container)

        splitter.addWidget(self.exact_tree)
        splitter.addWidget(compare_scroll)
        splitter.setSizes([650, 600])
        layout.addWidget(splitter)

        btn_bar = QHBoxLayout()
        btn_auto_select = QPushButton("Kopyaları Otomatik İşaretle (İlkini Koru)")
        btn_auto_select.clicked.connect(lambda: self._auto_check_duplicates(self.exact_tree))

        btn_trash = QPushButton("İşaretlileri Geri Dönüşüm Kutusuna Gönder")
        btn_trash.setStyleSheet("background-color: #b91c1c; color: white; font-weight: bold; padding: 6px;")
        btn_trash.clicked.connect(lambda: self._trash_checked_items(self.exact_tree))

        btn_bar.addWidget(btn_auto_select)
        btn_bar.addStretch()
        btn_bar.addWidget(btn_trash)
        layout.addLayout(btn_bar)

        self.tabs.addTab(tab, "Birebir Çiftler (0)")

    def _build_similar_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)

        splitter = QSplitter(Qt.Horizontal)
        self.similar_tree = QTreeWidget()
        self.similar_tree.setHeaderLabels(["Benzerlik Grubu / Dosya", "Boyut", "Çözünürlük", "Tam Yol"])
        self.similar_tree.header().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.similar_tree.itemSelectionChanged.connect(
            lambda: self._update_comparison_view(self.similar_tree, self.similar_compare_layout)
        )

        compare_scroll = QScrollArea()
        compare_scroll.setWidgetResizable(True)
        compare_container = QWidget()
        self.similar_compare_layout = QHBoxLayout(compare_container)
        compare_scroll.setWidget(compare_container)

        splitter.addWidget(self.similar_tree)
        splitter.addWidget(compare_scroll)
        splitter.setSizes([650, 600])
        layout.addWidget(splitter)

        btn_bar = QHBoxLayout()
        btn_keep_best = QPushButton("En Yüksek Çözünürlüklüyü Koru, Diğerlerini İşaretle")
        btn_keep_best.clicked.connect(self._auto_check_lower_res)

        btn_trash = QPushButton("İşaretlileri Geri Dönüşüm Kutusuna Gönder")
        btn_trash.setStyleSheet("background-color: #b91c1c; color: white; font-weight: bold; padding: 6px;")
        btn_trash.clicked.connect(lambda: self._trash_checked_items(self.similar_tree))

        btn_bar.addWidget(btn_keep_best)
        btn_bar.addStretch()
        btn_bar.addWidget(btn_trash)
        layout.addLayout(btn_bar)

        self.tabs.addTab(tab, "Benzer Fotoğraflar (0)")

    def _build_rename_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)

        controls = QHBoxLayout()
        self.pattern_input = QLineEdit("{date}_{prefix}_{seq}")
        self.pattern_input.setToolTip("Kullanılabilir etiketler: {date}, {prefix}, {seq}, {orig}")
        self.prefix_input = QLineEdit("IMG")

        btn_preview = QPushButton("Önizleme Oluştur (Dry-Run)")
        btn_preview.clicked.connect(self._preview_rename)

        btn_apply = QPushButton("Yeniden Adlandırmayı Uygula")
        btn_apply.setStyleSheet("background-color: #15803d; color: white; font-weight: bold; padding: 6px;")
        btn_apply.clicked.connect(self._apply_rename)

        btn_undo = QPushButton("Son İşlemi Geri Al (Undo)")
        btn_undo.clicked.connect(self._undo_rename)

        controls.addWidget(QLabel("Şablon:"))
        controls.addWidget(self.pattern_input, stretch=2)
        controls.addWidget(QLabel("Ön Ek:"))
        controls.addWidget(self.prefix_input, stretch=1)
        controls.addWidget(btn_preview)
        controls.addWidget(btn_apply)
        controls.addWidget(btn_undo)
        layout.addLayout(controls)

        self.rename_table = QTableWidget(0, 2)
        self.rename_table.setHorizontalHeaderLabels(["Mevcut Dosya Yolu", "Yeni Dosya Yolu (Önizleme)"])
        self.rename_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.rename_table)

        self.tabs.addTab(tab, "Toplu Yeniden Adlandırma")

    def _select_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Fotoğraf Klasörü Seç")
        if folder:
            self.folder_input.setText(folder)

    def _start_scan(self) -> None:
        folder = self.folder_input.text().strip()
        if not folder or not os.path.isdir(folder):
            QMessageBox.warning(self, "Uyarı", "Lütfen geçerli bir klasör seçin.")
            return

        self.btn_scan.setEnabled(False)
        self.btn_cancel.setEnabled(True)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.status_label.setText("Tarama başlatılıyor...")

        worker = ScanWorker(
            scanner=self.scanner,
            folder=folder,
            similarity_threshold=self.threshold_spin.value(),
            use_ai=self.ai_checkbox.isChecked(),
        )
        worker.signals.progress.connect(self._on_scan_progress)
        worker.signals.finished.connect(self._on_scan_finished)
        worker.signals.error.connect(self._on_scan_error)
        self.thread_pool.start(worker)

    def _cancel_scan(self) -> None:
        self.scanner.cancel()
        self.status_label.setText("İptal ediliyor...")

    def _on_scan_progress(self, current: int, total: int, message: str) -> None:
        self.progress_bar.setMaximum(max(total, 1))
        self.progress_bar.setValue(current)
        self.status_label.setText(f"[{current}/{total}] {message}")

    def _on_scan_error(self, err: str) -> None:
        self.btn_scan.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        self.progress_bar.setVisible(False)
        QMessageBox.critical(self, "Tarama Hatası", err)

    def _on_scan_finished(self, result: dict) -> None:
        self.btn_scan.setEnabled(True)
        self.btn_cancel.setEnabled(False)
        self.progress_bar.setVisible(False)

        if result.get("cancelled"):
            self.status_label.setText("Tarama kullanıcı tarafından iptal edildi.")
            return

        self.scan_results = result
        exact = result.get("exact_duplicates", [])
        similar = result.get("similar_groups", [])

        self._populate_tree(self.exact_tree, exact, "Çift Grup")
        self._populate_tree(self.similar_tree, similar, "Benzer Grup")

        self.tabs.setTabText(0, f"Birebir Çiftler ({len(exact)})")
        self.tabs.setTabText(1, f"Benzer Fotoğraflar ({len(similar)})")
        self.status_label.setText(
            f"Tamamlandı: {result.get('total_scanned', 0)} fotoğraf tarandı | "
            f"{len(exact)} çift grup, {len(similar)} benzer grup bulundu."
        )

    def _populate_tree(self, tree: QTreeWidget, groups: list[list[dict]], label_prefix: str) -> None:
        tree.clear()
        for idx, group in enumerate(groups, start=1):
            group_item = QTreeWidgetItem(tree, [f"{label_prefix} #{idx} ({len(group)} dosya)", "", "", ""])
            group_item.setExpanded(True)
            for rec in group:
                p = Path(rec["path"])
                res_str = f"{rec.get('width', 0)}x{rec.get('height', 0)}"
                child = QTreeWidgetItem(
                    group_item,
                    [p.name, format_bytes(rec["size"]), res_str, rec["path"]],
                )
                child.setFlags(child.flags() | Qt.ItemIsUserCheckable)
                child.setCheckState(0, Qt.Unchecked)
                child.setData(0, Qt.UserRole, rec)

    def _update_comparison_view(self, tree: QTreeWidget, layout: QHBoxLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        selected = tree.selectedItems()
        if not selected:
            return

        item = selected[0]
        group_item = item if item.parent() is None else item.parent()

        for i in range(group_item.childCount()):
            child = group_item.child(i)
            rec = child.data(0, Qt.UserRole)
            if not rec:
                continue

            card = QFrame()
            card.setFrameShape(QFrame.StyledPanel)
            card_layout = QVBoxLayout(card)

            img_label = QLabel()
            img_label.setAlignment(Qt.AlignCenter)
            pix = load_pixmap_safe(rec["path"], max_size=320)
            if not pix.isNull():
                img_label.setPixmap(pix)
            else:
                img_label.setText("Önizleme Yüklenemedi")

            info = QLabel(
                f"<b>{Path(rec['path']).name}</b><br>"
                f"Boyut: {format_bytes(rec['size'])}<br>"
                f"Çözünürlük: {rec.get('width', 0)}x{rec.get('height', 0)}<br>"
                f"EXIF: {rec.get('exif_date') or 'Yok'}"
            )
            info.setWordWrap(True)

            card_layout.addWidget(img_label)
            card_layout.addWidget(info)
            layout.addWidget(card)

    def _auto_check_duplicates(self, tree: QTreeWidget) -> None:
        for i in range(tree.topLevelItemCount()):
            group_item = tree.topLevelItem(i)
            for j in range(group_item.childCount()):
                child = group_item.child(j)
                child.setCheckState(0, Qt.Unchecked if j == 0 else Qt.Checked)

    def _auto_check_lower_res(self) -> None:
        for i in range(self.similar_tree.topLevelItemCount()):
            group_item = self.similar_tree.topLevelItem(i)
            best_idx = 0
            best_pixels = -1
            for j in range(group_item.childCount()):
                rec = group_item.child(j).data(0, Qt.UserRole)
                pixels = (rec.get("width") or 0) * (rec.get("height") or 0)
                if pixels > best_pixels:
                    best_pixels = pixels
                    best_idx = j
            for j in range(group_item.childCount()):
                group_item.child(j).setCheckState(0, Qt.Unchecked if j == best_idx else Qt.Checked)

    def _trash_checked_items(self, tree: QTreeWidget) -> None:
        to_trash = []
        for i in range(tree.topLevelItemCount()):
            group_item = tree.topLevelItem(i)
            for j in range(group_item.childCount()):
                child = group_item.child(j)
                if child.checkState(0) == Qt.Checked:
                    to_trash.append(child)

        if not to_trash:
            QMessageBox.information(self, "Bilgi", "Silinecek işaretli dosya bulunamadı.")
            return

        reply = QMessageBox.question(
            self,
            "Onay",
            f"{len(to_trash)} adet dosya Windows Geri Dönüşüm Kutusu'na gönderilsin mi?",
        )
        if reply != QMessageBox.Yes:
            return

        deleted = 0
        for child in to_trash:
            rec = child.data(0, Qt.UserRole)
            try:
                send2trash(rec["path"])
                parent = child.parent()
                parent.removeChild(child)
                deleted += 1
            except Exception as e:
                QMessageBox.warning(self, "Hata", f"{rec['path']} silinemedi:\n{e}")

        self.status_label.setText(f"{deleted} dosya Geri Dönüşüm Kutusu'na taşındı.")

    def _preview_rename(self) -> None:
        records = self.scan_results.get("all_records", [])
        if not records:
            QMessageBox.information(self, "Bilgi", "Önce bir klasör tarayın.")
            return

        self.rename_plan = self.renamer.generate_preview(
            records=records,
            pattern=self.pattern_input.text().strip() or "{date}_{seq}",
            prefix=self.prefix_input.text().strip() or "IMG",
        )

        self.rename_table.setRowCount(len(self.rename_plan))
        for row, (old_p, new_p) in enumerate(self.rename_plan):
            self.rename_table.setItem(row, 0, QTableWidgetItem(old_p))
            self.rename_table.setItem(row, 1, QTableWidgetItem(new_p))

        self.status_label.setText(f"Önizleme hazır: {len(self.rename_plan)} dosyanın adı değişecek.")

    def _apply_rename(self) -> None:
        if not self.rename_plan:
            QMessageBox.information(self, "Bilgi", "Önce 'Önizleme Oluştur' butonuna basın.")
            return

        count, errors = self.renamer.execute_rename(self.rename_plan)
        self.rename_plan = []
        self.rename_table.setRowCount(0)

        msg = f"{count} dosyanın adı başarıyla değiştirildi."
        if errors:
            msg += f"\n\nHatalar ({len(errors)}):\n" + "\n".join(errors[:5])
        QMessageBox.information(self, "Sonuç", msg)
        self.status_label.setText(f"{count} dosya yeniden adlandırıldı.")

    def _undo_rename(self) -> None:
        reverted, errors = self.renamer.undo_last_batch()
        msg = f"{reverted} dosya eski adına döndürüldü."
        if errors:
            msg += "\n\n" + "\n".join(errors[:5])
        QMessageBox.information(self, "Geri Al (Undo)", msg)
        self.status_label.setText(f"Geri alma tamamlandı: {reverted} dosya.")
