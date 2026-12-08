# Changelog

All notable changes to **PhotoOrganizer Pro** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Planned
- GPS reverse-geocoding folder templates (`{country}/{city}`).
- Non-destructive XMP sidecar metadata writer.

## [0.2.0] - 2026-12-08

### Added
- **RAW Camera Format Support (`photo_organizer_pro/core/raw_support.py`):**
  - Added indexing, EXIF timestamp extraction, dimension reading, and perceptual hashing for `.cr2`, `.cr3`, `.nef`, `.nrw`, `.arw`, `.dng`, `.orf`, `.rw2`, `.raf`, `.pef`, and `.srw`.
  - Integrated optional `PyExifTool` batch metadata extraction and `rawpy` embedded-thumbnail/demosaic decoding with pure-Python binary TIFF/EXIF header fallback when external binaries are absent.
- **Directory-Tree Organization Mode (`photo_organizer_pro/core/organizer.py`):**
  - Chronological folder sorting (`YYYY/MM`, `YYYY/MM/DD`, `YYYY/YYYY-MM-DD`, or `YYYY/CameraModel`) with Copy or Move modes.
  - Collision-safe atomic file placement, dry-run preview table, empty directory cleanup, and full SQLite-backed **Undo** rollback (`file_batches`).
- **Perceptual Similarity Presets & Blur Detection (`photo_organizer_pro/core/blur.py`):**
  - Added Laplacian-variance sharpness scoring (`blur_score`) cached in SQLite (`files.blur_score`) to detect out-of-focus / blurry shots.
  - Added UI similarity presets (*Strict / Burst*, *Balanced*, *Loose*, *Custom*) and one-click **"Keep Sharpest & Highest-Res"** auto-selection in the Similar Photos tab.
- **Automated Test Suite & GitHub CI/CD Workflows (`tests/`, `.github/workflows/`):**
  - Added `pytest` test suite covering SQLite caching/migrations, exact/perceptual/blur scanning, atomic batch renaming, directory-tree organization with undo, and RAW embedded preview parsing.
  - Added GitHub Actions pipelines for **Ruff lint & format**, cross-platform **Pytest matrix** (Linux/Windows/macOS), **CodeQL** security analysis, **PyInstaller multi-OS Release** packaging, and **Dependabot**.

### Changed
- Upgraded SQLite schema (`CacheDatabase`) with automatic `ALTER TABLE` migration for `blur_score`, `camera_model`, and `is_raw` columns.
- Unified batch rename and directory organization operations into a shared atomic transaction log (`file_batches`) supporting multi-step undo.

## [0.1.0] - 2026-12-08

### Added
- **Two-Stage Exact Duplicate Engine:** File size grouping followed by 4 KB partial `BLAKE2b` and full-file `BLAKE2b` cryptographic verification.
- **Perceptual & AI Near-Duplicate Detection:**
  - Classic `dHash` and `pHash` Hamming-distance clustering with automatic EXIF orientation transposition.
  - Optional semantic similarity mode using `CLIP` (`clip-ViT-B-32`) embeddings and `FAISS` inner-product vector search.
- **SQLite WAL Cache (`photo_organizer_pro/core/database.py`):** Persistent caching of file sizes, `mtime`, cryptographic/perceptual hashes, EXIF timestamps, image dimensions, and CLIP embeddings.
- **Atomic Batch Renamer (`photo_organizer_pro/core/renamer.py`):**
  - Template-driven renaming (`{date}`, `{prefix}`, `{seq}`, `{orig}`) sorted chronologically by EXIF `DateTimeOriginal`.
  - Collision-free sequence numbering for burst-mode shots.
  - Dry-run preview table and single-click database-backed **Undo** rollback.
- **Cross-Platform PySide6 Desktop UI (`photo_organizer_pro/ui/main_window.py`):**
  - Non-blocking background scanning via `QThreadPool` and `QRunnable`.
  - Side-by-side visual comparison cards with resolution, file size, and EXIF metadata.
  - One-click auto-selection helpers (keep first duplicate / keep highest resolution) and safe deletion via `send2trash`.
- **Windows Path & File Handle Safety (`photo_organizer_pro/utils/win_paths.py`):** Extended-length path support (`\\?\` and `\\?\UNC\`) to bypass `MAX_PATH` limits and strict context-managed image readers to prevent file-locking errors.
- **Modern PEP 621 Packaging (`pyproject.toml`):** Standardized `uv` and `hatchling` project layout with `photo-organizer` CLI/GUI entry point and optional dependency groups (`ai`, `build`, `dev`).
