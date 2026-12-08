# Changelog

All notable changes to **PhotoOrganizer Pro** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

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
