from PySide6.QtCore import QObject, QRunnable, Signal, Slot

from photo_organizer_pro.core.scanner import PhotoScanner


class WorkerSignals(QObject):
    progress = Signal(int, int, str)
    finished = Signal(dict)
    error = Signal(str)


class ScanWorker(QRunnable):
    """Arayüzü dondurmadan arka planda tarama yapan QRunnable işçisi."""

    def __init__(
        self,
        scanner: PhotoScanner,
        folder: str,
        similarity_threshold: int = 6,
        use_ai: bool = False,
        ai_threshold: float = 0.92,
        blur_threshold: float = 45.0,
    ):
        super().__init__()
        self.scanner = scanner
        self.folder = folder
        self.similarity_threshold = similarity_threshold
        self.use_ai = use_ai
        self.ai_threshold = ai_threshold
        self.blur_threshold = blur_threshold
        self.signals = WorkerSignals()

    @Slot()
    def run(self) -> None:
        try:
            result = self.scanner.scan_folder(
                folder=self.folder,
                similarity_threshold=self.similarity_threshold,
                use_ai=self.use_ai,
                ai_threshold=self.ai_threshold,
                blur_threshold=self.blur_threshold,
                progress_cb=lambda cur, tot, msg: self.signals.progress.emit(cur, tot, msg),
            )
            self.signals.finished.emit(result)
        except Exception as e:
            self.signals.error.emit(str(e))
