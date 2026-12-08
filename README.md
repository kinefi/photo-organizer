[![Python](https://img.shields.io/badge/Python-3.11%2B-3776ab?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![PySide6](https://img.shields.io/badge/UI-PySide6_Qt6-41cd52?style=for-the-badge&logo=qt&logoColor=white)](https://doc.qt.io/qtforpython-6/)
[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg?style=for-the-badge)](LICENSE)

# PhotoOrganizer Pro

A fast, multi-threaded desktop application for deduplicating, grouping visually similar photos, detecting blurry shots, and batch-renaming or organizing image archives. It runs completely offline on Windows, Linux, and macOS, keeping all image analysis and metadata processing local on your machine.

## Desktop Application

Built with PySide6 (Qt 6), SQLite, and Pillow, PhotoOrganizer Pro combines cryptographic hashing, perceptual hashing, Laplacian blur scoring, and optional CLIP/FAISS vector search to clean and organize large photo libraries—including RAW camera files—without freezing the UI.

### Features

- Detect exact duplicate files using a two-stage pipeline (file size matching, 4 KB partial `BLAKE2b`, and full `BLAKE2b` hashing).
- Group visually similar photos (burst shots, resized copies, minor edits) via `dHash` and `pHash` Hamming distances with quick presets (*Strict*, *Balanced*, *Loose*, *Custom*).
- Optionally enable AI semantic similarity using `CLIP` (`clip-ViT-B-32`) embeddings and `FAISS` vector indexing.
- Measure image sharpness via Laplacian variance (`blur_score`) and automatically keep the sharpest, highest-resolution shot in burst groups.
- Index and preview camera **RAW** formats (`.cr2`, `.cr3`, `.nef`, `.arw`, `.dng`, `.orf`, `.rw2`, `.raf`, `.pef`, `.srw`) via `ExifTool` / `rawpy` or built-in binary TIFF/EXIF header fallback.
- Organize photos into chronological directory trees (`YYYY/MM`, `YYYY/MM/DD`, `YYYY/YYYY-MM-DD`, or `YYYY/CameraModel`) in **Move** or **Copy** mode with dry-run preview and **Undo**.
- Batch-rename photos chronologically using customizable EXIF templates (`{date}`, `{prefix}`, `{seq}`, `{orig}`) with burst-mode collision protection and single-click **Undo**.
- Move unwanted files safely to the OS Recycle Bin / Trash via `send2trash`.
- Cache hashes, EXIF dates, camera models, sharpness scores, and embeddings in a WAL-enabled SQLite database for near-instant subsequent scans.
- Handle Windows `MAX_PATH` (>260 characters) and UNC network paths seamlessly (`\\?\`).

### Libraries & Technologies

- **Package manager & build backend:** `uv` + `hatchling` (`pyproject.toml`)
- **UI framework:** PySide6 (Qt 6) with `QThreadPool` / `QRunnable` background workers
- **Image, Blur & Hash processing:** `Pillow`, `pillow-heif`, `ImageHash`, `numpy`, `scipy`
- **Optional RAW support:** `PyExifTool` (requires `exiftool` binary) and `rawpy`
- **Optional AI vector search:** `sentence-transformers` (CLIP) and `faiss-cpu`
- **Caching & Undo history:** Built-in `sqlite3` (WAL mode)
- **Safe deletion:** `send2trash`

### Installation

PhotoOrganizer Pro runs natively on **Windows**, **GNU/Linux**, and **macOS**.

#### Windows

No external system packages are required on Windows 10/11. Clone or extract the repository and install dependencies using `uv`.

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

Optional extras can be combined as needed:

```bash
# RAW camera decoding & ExifTool wrapper:
uv sync --extra raw

# AI semantic similarity (CLIP + FAISS):
uv sync --extra ai

# Install all optional features:
uv sync --all-extras
```

### Running the desktop application

- **Standard:** `uv run photo-organizer`
- **Development:** `uv run python -m photo_organizer_pro.main`

### Development, Testing & CI/CD

This project uses `ruff` for linting/formatting and `pytest` for unit & integration testing.

- **Install dev dependencies & git hooks:**
  ```bash
  uv sync --extra dev
  uv run pre-commit install
  ```
- **Run linter & formatter checks:**
  ```bash
  uv run ruff check .
  uv run ruff format --check .
  ```
- **Run test suite:**
  ```bash
  uv run pytest
  ```
- **GitHub Actions Workflows (`.github/workflows/`):**
  - `ci.yml`: Runs Ruff lint/format checks and `pytest` across Ubuntu, Windows, and macOS on Python 3.11 & 3.12.
  - `codeql.yml`: Runs weekly and per-PR CodeQL security & code-quality static analysis.
  - `release.yml`: Builds standalone PyInstaller archives for Windows, Linux, and macOS plus Python wheels on version tags (`v*.*.*`).

### Standalone build (Windows / Linux / macOS)

Install the optional build dependencies and create a standalone platform executable:

```bash
uv sync --extra build
uv run pyinstaller --noconfirm --onefile --windowed --name "PhotoOrganizerPro" photo_organizer_pro/main.py
```

## License

This project is licensed under the Apache License 2.0. See [LICENSE](LICENSE) for details.
