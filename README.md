[![Python](https://img.shields.io/badge/Python-3.11%2B-3776ab?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![PySide6](https://img.shields.io/badge/UI-PySide6_Qt6-41cd52?style=for-the-badge&logo=qt&logoColor=white)](https://doc.qt.io/qtforpython-6/)
[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg?style=for-the-badge)](LICENSE)

# PhotoOrganizer Pro

A fast, multi-threaded desktop application for deduplicating, grouping visually similar photos, and batch-renaming image archives. It runs completely offline on Windows, Linux, and macOS, keeping all image analysis and metadata processing local on your machine.

## Desktop Application

Built with PySide6 (Qt 6), SQLite, and Pillow, PhotoOrganizer Pro combines cryptographic hashing, perceptual hashing, and optional CLIP/FAISS vector search to clean and organize large photo libraries without freezing the UI.

### Features

- Detect exact duplicate files using a two-stage pipeline (file size matching, 4 KB partial `BLAKE2b`, and full `BLAKE2b` hashing).
- Group visually similar photos (burst shots, resized copies, minor edits) via `dHash` and `pHash` Hamming distances.
- Optionally enable AI semantic similarity using `CLIP` (`clip-ViT-B-32`) embeddings and `FAISS` vector indexing.
- Compare duplicate and similar photo groups side by side with resolution, file size, and EXIF timestamp metadata.
- Auto-select duplicates with one click while preserving the original or highest-resolution image.
- Move unwanted files safely to the OS Recycle Bin / Trash via `send2trash`.
- Batch-rename photos chronologically using customizable EXIF templates (`{date}`, `{prefix}`, `{seq}`, `{orig}`) with burst-mode collision protection.
- Preview all rename operations in a dry-run table and revert the last batch with single-click **Undo**.
- Cache hashes, EXIF dates, and embeddings in a WAL-enabled SQLite database for near-instant subsequent scans.
- Handle Windows `MAX_PATH` (>260 characters) and UNC network paths seamlessly (`\\?\`).
- Support standard formats (`.jpg`, `.png`, `.webp`, `.bmp`, `.tiff`) as well as Apple `.heic`/`.heif` via `pillow-heif`.

### Libraries & Technologies

- **Package manager & build backend:** `uv` + `hatchling` (`pyproject.toml`)
- **UI framework:** PySide6 (Qt 6) with `QThreadPool` / `QRunnable` background workers
- **Image & Hash processing:** `Pillow`, `pillow-heif`, `ImageHash`, `numpy`, `scipy`
- **Optional AI vector search:** `sentence-transformers` (CLIP) and `faiss-cpu`
- **Caching & Undo history:** Built-in `sqlite3` (WAL mode)
- **Safe deletion:** `send2trash`

### Installation

PhotoOrganizer Pro runs natively on **Windows**, **GNU/Linux**, and **macOS**.

#### Windows

No external system packages are required on Windows 10/11. Clone or extract the repository and install dependencies using `uv` (or `pip install -e .`).

#### Linux system dependencies (Ubuntu/Debian, X11)

PySide6 includes Qt, but the X11 platform plugin also requires system libraries:

```bash
sudo apt install libgl1 libegl1 libxkbcommon0 libxkbcommon-x11-0 \
    libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1 libxcb-shape0 libxcb-xkb1
```

Running the desktop UI requires an active X11 or Wayland display. Headless containers require display forwarding or a virtual desktop.

#### Install dependencies

Using `uv` to manage the virtual environment and dependencies from `pyproject.toml`:

```bash
uv sync
```

To include optional AI (`CLIP` + `FAISS`) similarity dependencies:

```bash
uv sync --extra ai
```

### Running the desktop application

- **Standard:** `uv run photo-organizer`
- **Development:** `uv run python -m photo_organizer_pro.main`

### Development

This project uses `ruff` for linting and formatting via `pre-commit`.

- **Install dev dependencies & hooks:**
  ```bash
  uv sync --extra dev
  uv run pre-commit install
  ```
- **Run linter manually:** `uv run ruff check .`

### Standalone build (Windows / Linux / macOS)

Install the optional build dependencies and create a standalone platform executable:

```bash
uv sync --extra build
uv run pyinstaller --noconfirm --onefile --windowed --name "PhotoOrganizerPro" photo_organizer_pro/main.py
```

## License

This project is licensed under the Apache License 2.0. See [LICENSE](LICENSE) for details.
