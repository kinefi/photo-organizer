import os
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QThreadPool
from PySide6.QtGui import QImage, QImageReader, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)
from send2trash import send2trash

from photo_organizer_pro.core.ai_similarity import AI_AVAILABLE
from photo_organizer_pro.core.database import CacheDatabase
from photo_organizer_pro.core.organizer import FOLDER_SCHEMES, DirectoryOrganizer
from photo_organizer_pro.core.raw_support import is_raw_file, open_raw_preview_image
from photo_organizer_pro.core.renamer import BatchRenamer
from photo_organizer_pro.core.scanner import PhotoScanner
from photo_organizer_pro.ui.workers import ScanWorker
from photo_organizer_pro.utils.win_paths import to_extended_path

SIMILARITY_PRESETS = {
    "Katı / Seri Çekim (3)": 3,
    "Dengeli (6)": 6,
    "Esnek (10)": 10,
    "Özel": -1,
}


def format_bytes(size: int) -> str:
    for unit in ["B", "KB", "MB", "GB"]:
        if size < 1024:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def load_pixmap_safe(filepath: str, max_size: int = 340) -> QPixmap:
    """Standart ve RAW dosyalar için dosya kilitlemeden güvenli küçük resim yükler."""
    if is_raw_file(filepath):
        pil_img = open_raw_preview_image(to_extended_path(filepath))
        if pil_img is not None:
            try:
                pil_img.thumbnail((max_size, max_size))
                rgb = pil_img.convert("RGB")
                data = rgb.tobytes("raw", "RGB")
                qimg = QImage(data, rgb.width, rgb.height, rgb.width * 3, QImage.Format_RGB888)
                return QPixmap.fromImage(qimg.copy())
            finally:
                pil_img.close()
        return QPixmap()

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
        self.setWindowTitle("PhotoOrganizer Pro v0.2.0 — Çift Bulucu, RAW & Klasör Düzenleyici")
        self.resize(1340, 860)

        self.db = CacheDatabase()
        self.scanner = PhotoScanner(self.db)
        self.renamer = BatchRenamer(self.db)
        self.organizer = DirectoryOrganizer(self.db)
        self.thread_pool = QThreadPool.globalInstance()

        self.scan_results = {}
        self.rename_plan = []
        self.organize_plan = []

        self._setup_ui()

    def _setup_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)

        top_bar = QHBoxLayout()
        self.folder_input = QLineEdit()
        self.folder_input.setPlaceholderText(
            "Taranacak fotoğraf klasörünü seçin (JPG, PNG, HEIC, CR2, NEF, ARW, DNG)..."
        )
        btn_browse = QPushButton("Klasör Seç")
        btn_browse.clicked.connect(self._select_folder)

        self.preset_combo = QComboBox()
        self.preset_combo.addItems(list(SIMILARITY_PRESETS.keys()))
        self.preset_combo.setCurrentText("Dengeli (6)")
        self.preset_combo.currentTextChanged.connect(self._on_preset_changed)

        self.threshold_spin = QSpinBox()
        self.threshold_spin.setRange(0, 20)
        self.threshold_spin.setValue(6)
        self.threshold_spin.valueChanged.connect(self._on_threshold_manual_change)

        self.blur_spin = QDoubleSpinBox()
        self.blur_spin.setRange(5.0, 500.0)
        self.blur_spin.setValue(45.0)
        self.blur_spin.setSingleStep(5.0)
        self.blur_spin.setToolTip("Bu skorun altındaki fotoğraflar bulanık kabul edilir.")

        self.ai_checkbox = QCheckBox("AI CLIP/FAISS")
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
        top_bar.addWidget(QLabel("Benzerlik:"))
        top_bar.addWidget(self.preset_combo)
        top_bar.addWidget(self.threshold_spin)
        top_bar.addWidget(QLabel("Bulanıklık Eşiği:"))
        top_bar.addWidget(self.blur_spin)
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
        self._build_blurry_tab()
        self._build_organize_tab()
        self._build_rename_tab()

        self.status_label = QLabel("Hazır.")
        self.statusBar().addWidget(self.status_label)

    def _on_preset_changed(self, text: str) -> None:
        val = SIMILARITY_PRESETS.get(text, -1)
        if val >= 0:
            self.threshold_spin.blockSignals(True)
            self.threshold_spin.setValue(val)
            self.threshold_spin.blockSignals(False)

    def _on_threshold_manual_change(self, val: int) -> None:
        matched = "Özel"
        for label, preset_val in SIMILARITY_PRESETS.items():
            if preset_val == val:
                matched = label
                break
        self.preset_combo.blockSignals(True)
        self.preset_combo.setCurrentText(matched)
        self.preset_combo.blockSignals(False)

    def _build_duplicates_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)

        splitter = QSplitter(Qt.Horizontal)
        self.exact_tree = QTreeWidget()
        self.exact_tree.setHeaderLabels(
            ["Grup / Dosya Adı", "Boyut", "Çözünürlük", "Netlik", "Tam Yol"]
        )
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
        splitter.setSizes([680, 620])
        layout.addWidget(splitter)

        btn_bar = QHBoxLayout()
        btn_auto_select = QPushButton("Kopyaları Otomatik İşaretle (İlkini Koru)")
        btn_auto_select.clicked.connect(lambda: self._auto_check_duplicates(self.exact_tree))

        btn_trash = QPushButton("İşaretlileri Geri Dönüşüm Kutusuna Gönder")
        btn_trash.setStyleSheet(
            "background-color: #b91c1c; color: white; font-weight: bold; padding: 6px;"
        )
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
        self.similar_tree.setHeaderLabels(
            ["Benzerlik Grubu / Dosya", "Boyut", "Çözünürlük", "Netlik", "Tam Yol"]
        )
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
        splitter.setSizes([680, 620])
        layout.addWidget(splitter)

        btn_bar = QHBoxLayout()
        btn_keep_sharpest = QPushButton("En Net ve Yüksek Çözünürlüklüyü Koru, Diğerlerini İşaretle")
        btn_keep_sharpest.clicked.connect(self._auto_check_best_quality)

        btn_trash = QPushButton("İşaretlileri Geri Dönüşüm Kutusuna Gönder")
        btn_trash.setStyleSheet(
            "background-color: #b91c1c; color: white; font-weight: bold; padding: 6px;"
        )
        btn_trash.clicked.connect(lambda: self._trash_checked_items(self.similar_tree))

        btn_bar.addWidget(btn_keep_sharpest)
        btn_bar.addStretch()
        btn_bar.addWidget(btn_trash)
        layout.addLayout(btn_bar)

        self.tabs.addTab(tab, "Benzer Fotoğraflar (0)")

    def _build_blurry_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)

        splitter = QSplitter(Qt.Horizontal)
        self.blurry_tree = QTreeWidget()
        self.blurry_tree.setHeaderLabels(
            ["Bulanık Fotoğraf", "Netlik Skoru", "Çözünürlük", "Boyut", "Tam Yol"]
        )
        self.blurry_tree.header().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.blurry_tree.itemSelectionChanged.connect(self._update_blurry_preview)

        preview_scroll = QScrollArea()
        preview_scroll.setWidgetResizable(True)
        preview_container = QWidget()
        self.blurry_preview_layout = QVBoxLayout(preview_container)
        preview_scroll.setWidget(preview_container)

        splitter.addWidget(self.blurry_tree)
        splitter.addWidget(preview_scroll)
        splitter.setSizes([720, 580])
        layout.addWidget(splitter)

        btn_bar = QHBoxLayout()
        btn_select_all = QPushButton("Tüm Bulanıkları İşaretle")
        btn_select_all.clicked.connect(self._check_all_blurry)

        btn_trash = QPushButton("İşaretli Bulanıkları Geri Dönüşüm Kutusuna Gönder")
        btn_trash.setStyleSheet(
            "background-color: #b91c1c; color: white; font-weight: bold; padding: 6px;"
        )
        btn_trash.clicked.connect(self._trash_checked_blurry)

        btn_bar.addWidget(btn_select_all)
        btn_bar.addStretch()
        btn_bar.addWidget(btn_trash)
        layout.addLayout(btn_bar)

        self.tabs.addTab(tab, "Bulanık Tespiti (0)")

    def _build_organize_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)

        top_controls = QHBoxLayout()
        self.org_target_input = QLineEdit()
        self.org_target_input.setPlaceholderText(
            "Hedef ana klasörü seçin (boş bırakılırsa kaynak klasör kullanılır)..."
        )
        btn_org_browse = QPushButton("Hedef Seç")
        btn_org_browse.clicked.connect(self._select_org_target)

        self.org_scheme_combo = QComboBox()
        self.org_scheme_combo.addItems(list(FOLDER_SCHEMES.keys()))

        self.org_mode_combo = QComboBox()
        self.org_mode_combo.addItems(["Taşı (Move)", "Kopyala (Copy)"])

        btn_org_preview = QPushButton("Klasör Planı Önizle (Dry-Run)")
        btn_org_preview.clicked.connect(self._preview_organize)

        btn_org_apply = QPushButton("Klasörlemeyi Uygula")
        btn_org_apply.setStyleSheet(
            "background-color: #15803d; color: white; font-weight: bold; padding: 6px;"
        )
        btn_org_apply.clicked.connect(self._apply_organize)

        btn_org_undo = QPushButton("Son İşlemi Geri Al (Undo)")
        btn_org_undo.clicked.connect(self._undo_last_batch)

        top_controls.addWidget(self.org_target_input, stretch=3)
        top_controls.addWidget(btn_org_browse)
        top_controls.addWidget(QLabel("Düzen:"))
        top_controls.addWidget(self.org_scheme_combo)
        top_controls.addWidget(self.org_mode_combo)
        top_controls.addWidget(btn_org_preview)
        top_controls.addWidget(btn_org_apply)
        top_controls.addWidget(btn_org_undo)
        layout.addLayout(top_controls)

        self.organize_table = QTableWidget(0, 2)
        self.organize_table.setHorizontalHeaderLabels(
            ["Kaynak Dosya", "Hedef Klasör Yolu (Önizleme)"]
        )
        self.organize_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.organize_table)

        self.tabs.addTab(tab, "Klasör Ağacı Düzenleme")

    def _build_rename_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)

        controls = QHBoxLayout()
        self.pattern_input = QLineEdit("{date}_{prefix}_{seq}")
        self.pattern_input.setToolTip(
            "Kullanılabilir etiketler: {date}, {prefix}, {seq}, {orig}, {camera}"
        )
        self.prefix_input = QLineEdit("IMG")

        btn_preview = QPushButton("Önizleme Oluştur (Dry-Run)")
        btn_preview.clicked.connect(self._preview_rename)

        btn_apply = QPushButton("Yeniden Adlandırmayı Uygula")
        btn_apply.setStyleSheet(
            "background-color: #15803d; color: white; font-weight: bold; padding: 6px;"
        )
        btn_apply.clicked.connect(self._apply_rename)

        btn_undo = QPushButton("Son İşlemi Geri Al (Undo)")
        btn_undo.clicked.connect(self._undo_last_batch)

        controls.addWidget(QLabel("Şablon:"))
        controls.addWidget(self.pattern_input, stretch=2)
        controls.addWidget(QLabel("Ön Ek:"))
        controls.addWidget(self.prefix_input, stretch=1)
        controls.addWidget(btn_preview)
        controls.addWidget(btn_apply)
        controls.addWidget(btn_undo)
        layout.addLayout(controls)

        self.rename_table = QTableWidget(0, 2)
        self.rename_table.setHorizontalHeaderLabels(
            ["Mevcut Dosya Yolu", "Yeni Dosya Yolu (Önizleme)"]
        )
        self.rename_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.rename_table)

        self.tabs.addTab(tab, "Toplu Yeniden Adlandırma")

    def _select_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Fotoğraf Klasörü Seç")
        if folder:
            self.folder_input.setText(folder)
            if not self.org_target_input.text().strip():
                self.org_target_input.setText(folder)

    def _select_org_target(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Hedef Ana Klasörü Seç")
        if folder:
            self.org_target_input.setText(folder)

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
            blur_threshold=self.blur_spin.value(),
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
        blurry = result.get("blurry_records", [])

        self._populate_tree(self.exact_tree, exact, "Çift Grup")
        self._populate_tree(self.similar_tree, similar, "Benzer Grup")
        self._populate_blurry_tree(blurry)

        self.tabs.setTabText(0, f"Birebir Çiftler ({len(exact)})")
        self.tabs.setTabText(1, f"Benzer Fotoğraflar ({len(similar)})")
        self.tabs.setTabText(2, f"Bulanık Tespiti ({len(blurry)})")
        self.status_label.setText(
            f"Tamamlandı: {result.get('total_scanned', 0)} fotoğraf | "
            f"{len(exact)} çift grup, {len(similar)} benzer grup, {len(blurry)} bulanık fotoğraf."
        )

    def _populate_tree(self, tree: QTreeWidget, groups: list[list[dict]], label_prefix: str) -> None:
        tree.clear()
        for idx, group in enumerate(groups, start=1):
            group_item = QTreeWidgetItem(
                tree, [f"{label_prefix} #{idx} ({len(group)} dosya)", "", "", "", ""]
            )
            group_item.setExpanded(True)
            for rec in group:
                p = Path(rec["path"])
                res_str = f"{rec.get('width', 0)}x{rec.get('height', 0)}"
                blur_str = f"{rec.get('blur_score', 0.0):.1f}"
                child = QTreeWidgetItem(
                    group_item,
                    [p.name, format_bytes(rec["size"]), res_str, blur_str, rec["path"]],
                )
                child.setFlags(child.flags() | Qt.ItemIsUserCheckable)
                child.setCheckState(0, Qt.Unchecked)
                child.setData(0, Qt.UserRole, rec)

    def _populate_blurry_tree(self, blurry_records: list[dict]) -> None:
        self.blurry_tree.clear()
        for rec in blurry_records:
            p = Path(rec["path"])
            res_str = f"{rec.get('width', 0)}x{rec.get('height', 0)}"
            item = QTreeWidgetItem(
                self.blurry_tree,
                [
                    p.name,
                    f"{rec.get('blur_score', 0.0):.1f}",
                    res_str,
                    format_bytes(rec["size"]),
                    rec["path"],
                ],
            )
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(0, Qt.Unchecked)
            item.setData(0, Qt.UserRole, rec)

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

            raw_badge = " [RAW]" if rec.get("is_raw") else ""
            info = QLabel(
                f"<b>{Path(rec['path']).name}{raw_badge}</b><br>"
                f"Boyut: {format_bytes(rec['size'])}<br>"
                f"Çözünürlük: {rec.get('width', 0)}x{rec.get('height', 0)}<br>"
                f"Netlik Skoru: {rec.get('blur_score', 0.0):.1f}<br>"
                f"Kamera: {rec.get('camera_model') or 'Bilinmiyor'}<br>"
                f"EXIF: {rec.get('exif_date') or 'Yok'}"
            )
            info.setWordWrap(True)

            card_layout.addWidget(img_label)
            card_layout.addWidget(info)
            layout.addWidget(card)

    def _update_blurry_preview(self) -> None:
        while self.blurry_preview_layout.count():
            item = self.blurry_preview_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        selected = self.blurry_tree.selectedItems()
        if not selected:
            return

        rec = selected[0].data(0, Qt.UserRole)
        if not rec:
            return

        img_label = QLabel()
        img_label.setAlignment(Qt.AlignCenter)
        pix = load_pixmap_safe(rec["path"], max_size=480)
        if not pix.isNull():
            img_label.setPixmap(pix)
        else:
            img_label.setText("Önizleme Yüklenemedi")

        info = QLabel(
            f"<b>{Path(rec['path']).name}</b><br>"
            f"Netlik Skoru (Laplacian): <b>{rec.get('blur_score', 0.0):.2f}</b><br>"
            f"Çözünürlük: {rec.get('width', 0)}x{rec.get('height', 0)} | Boyut: {format_bytes(rec['size'])}<br>"
            f"Yol: {rec['path']}"
        )
        info.setWordWrap(True)

        self.blurry_preview_layout.addWidget(img_label)
        self.blurry_preview_layout.addWidget(info)
        self.blurry_preview_layout.addStretch()

    def _auto_check_duplicates(self, tree: QTreeWidget) -> None:
        for i in range(tree.topLevelItemCount()):
            group_item = tree.topLevelItem(i)
            for j in range(group_item.childCount()):
                child = group_item.child(j)
                child.setCheckState(0, Qt.Unchecked if j == 0 else Qt.Checked)

    def _auto_check_best_quality(self) -> None:
        """Gruptaki en keskin (net) ve en yüksek çözünürlüklü kareyi korur, diğerlerini işaretler."""
        for i in range(self.similar_tree.topLevelItemCount()):
            group_item = self.similar_tree.topLevelItem(i)
            best_idx = 0
            best_score = -1.0
            for j in range(group_item.childCount()):
                rec = group_item.child(j).data(0, Qt.UserRole)
                pixels = (rec.get("width") or 0) * (rec.get("height") or 0)
                sharpness = rec.get("blur_score") or 1.0
                composite = pixels * (1.0 + min(sharpness, 500.0) / 100.0)
                if composite > best_score:
                    best_score = composite
                    best_idx = j
            for j in range(group_item.childCount()):
                group_item.child(j).setCheckState(0, Qt.Unchecked if j == best_idx else Qt.Checked)

    def _check_all_blurry(self) -> None:
        for i in range(self.blurry_tree.topLevelItemCount()):
            self.blurry_tree.topLevelItem(i).setCheckState(0, Qt.Checked)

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

    def _trash_checked_blurry(self) -> None:
        to_trash = []
        for i in range(self.blurry_tree.topLevelItemCount()):
            item = self.blurry_tree.topLevelItem(i)
            if item.checkState(0) == Qt.Checked:
                to_trash.append(item)

        if not to_trash:
            QMessageBox.information(self, "Bilgi", "Silinecek işaretli bulanık dosya yok.")
            return

        reply = QMessageBox.question(
            self,
            "Onay",
            f"{len(to_trash)} adet bulanık fotoğraf Geri Dönüşüm Kutusu'na gönderilsin mi?",
        )
        if reply != QMessageBox.Yes:
            return

        deleted = 0
        for item in to_trash:
            rec = item.data(0, Qt.UserRole)
            try:
                send2trash(rec["path"])
                idx = self.blurry_tree.indexOfTopLevelItem(item)
                self.blurry_tree.takeTopLevelItem(idx)
                deleted += 1
            except Exception as e:
                QMessageBox.warning(self, "Hata", f"{rec['path']} silinemedi:\n{e}")

        self.tabs.setTabText(2, f"Bulanık Tespiti ({self.blurry_tree.topLevelItemCount()})")
        self.status_label.setText(f"{deleted} bulanık dosya Geri Dönüşüm Kutusu'na taşındı.")

    def _preview_organize(self) -> None:
        records = self.scan_results.get("all_records", [])
        if not records:
            QMessageBox.information(self, "Bilgi", "Önce bir klasör tarayın.")
            return

        target_root = self.org_target_input.text().strip() or self.folder_input.text().strip()
        scheme_label = self.org_scheme_combo.currentText()
        template = FOLDER_SCHEMES[scheme_label]

        self.organize_plan = self.organizer.generate_plan(
            records=records,
            target_root=target_root,
            scheme_template=template,
        )

        self.organize_table.setRowCount(len(self.organize_plan))
        for row, (src_p, dst_p) in enumerate(self.organize_plan):
            self.organize_table.setItem(row, 0, QTableWidgetItem(src_p))
            self.organize_table.setItem(row, 1, QTableWidgetItem(dst_p))

        self.status_label.setText(f"Klasörleme önizlemesi hazır: {len(self.organize_plan)} dosya.")

    def _apply_organize(self) -> None:
        if not self.organize_plan:
            QMessageBox.information(self, "Bilgi", "Önce 'Klasör Planı Önizle' butonuna basın.")
            return

        mode = "copy" if "Copy" in self.org_mode_combo.currentText() else "move"
        count, errors = self.organizer.execute_plan(self.organize_plan, mode=mode)
        self.organize_plan = []
        self.organize_table.setRowCount(0)

        msg = f"{count} dosya başarıyla klasörlendi ({mode})."
        if errors:
            msg += f"\n\nHatalar ({len(errors)}):\n" + "\n".join(errors[:5])
        QMessageBox.information(self, "Sonuç", msg)
        self.status_label.setText(f"{count} dosya klasörlendi.")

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

    def _undo_last_batch(self) -> None:
        reverted, errors = self.renamer.undo_last_batch()
        msg = f"{reverted} dosya eski konumuna/adına döndürüldü."
        if errors:
            msg += "\n\n" + "\n".join(errors[:5])
        QMessageBox.information(self, "Geri Al (Undo)", msg)
        self.status_label.setText(f"Geri alma tamamlandı: {reverted} dosya.")
