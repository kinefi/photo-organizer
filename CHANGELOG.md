# Changelog

All notable changes to **PhotoOrganizer** (`https://github.com/kinefi/photo-organizer`) will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.5.0] - 2026-12-08

### Added
- **Plugin API for custom post-scan hooks (`photo_organizer/core/hooks.py`):** hooks load from the user `plugins` folder or the `photo_organizer.post_scan` entry-point group; failures are isolated from the scan.

### Changed
- **Breaking:** Python 3.13 or newer is now required; CI tests Python 3.13 only.
- The user interface, messages and code comments are now in English.
- The application is named **PhotoOrganizer** everywhere.
- New installations keep the SQLite cache in the application data directory. An existing `photo_cache.db` in the working directory is still used.
- The cache is rebuilt once on first launch to discard incorrect entries; undo history is kept.
- RAW+JPG pairs with the same name now get the same new name when renamed or organized.
- GitHub Actions updated to their latest releases; Dependabot now tracks `uv.lock`.

### Fixed
- The application failed to start because `QPointF` was imported from the wrong Qt module.
- Renaming or organizing could silently overwrite photos or `.xmp` sidecars.
- Writing XMP metadata discarded all other sidecar content, such as Lightroom or Darktable edits.
- Tagging reset ratings and labels, and rejecting blurry photos replaced existing tags.
- Modified files kept stale hashes and could be reported as exact duplicates.
- The capture date was read from the file's modification tag instead of `DateTimeOriginal`.
- Darktable-style `name.ext.xmp` sidecars were ignored.
- Undo failed across drives and lost history for steps it could not revert.
- "Refresh Map Clusters" raised an error.
- Trashed, moved or renamed files stayed in the result lists.
- A single unreadable file could abort the whole scan.
- SQLite connections were never closed.
- A test fixture drew invalid rectangles and failed on current Pillow.

## [0.4.0] - 2026-12-08

### Added
- **Offline Map-Based Location Clusters (`photo_organizer/core/geolocation.py`, `photo_organizer/ui/main_window.py`):**
  - Added a built-in world map view for geotagged photo archives with no external map or network dependency.
  - Groups nearby photos into distance-based clusters and supports configurable cluster radius.
  - Lists cluster locations and photo counts, with file previews for selected clusters.

## [0.3.0] - 2026-12-08

### Added
- **Offline GPS Reverse-Geocoding (`photo_organizer/core/geolocation.py`):**
  - Extracts decimal latitude/longitude coordinates from standard JPEG/HEIC/TIFF EXIF GPS IFD tags (`0x8825`) and RAW files via `ExifTool`.
  - Resolves coordinates completely offline to `{country}` and `{city}` tokens using `reverse_geocoder` (optional `--extra geo`) with a built-in Haversine world-city fallback catalog.
  - Added geolocation directory-tree templates (`{year}/{country}/{city}`, `{country}/{city}/{year}-{month}`) and batch-renaming tokens (`{country}`, `{city}`).
- **Non-Destructive XMP Sidecar Metadata Engine (`photo_organizer/core/xmp_sidecar.py`):**
  - Reads and writes Adobe Lightroom / Darktable compatible `.xmp` sidecar files (`xmp:Rating`, `xmp:Label`, `dc:subject`) without modifying original image or RAW binaries.
  - Added **XMP Sidecar & Geolocation Catalog** tab in the desktop UI plus one-click **"Flag Blurry as Rejected (XMP)"** action.
  - Automatically moves, copies, renames, and rolls back (Undo) companion `.xmp` sidecars alongside their parent image files.

### Changed
- Upgraded SQLite cache schema (`CacheDatabase`) with automatic `ALTER TABLE` migration for `latitude`, `longitude`, `country`, `city`, `xmp_rating`, `xmp_label`, and `xmp_tags` columns.
- Updated repository metadata and badges in `pyproject.toml` and `README.md` for `https://github.com/kinefi/photo-organizer`.

## [0.2.0] - 2026-12-08

### Added
- **RAW Camera Format Support (`photo_organizer/core/raw_support.py`):**
  - Added indexing, EXIF timestamp extraction, dimension reading, and perceptual hashing for `.cr2`, `.cr3`, `.nef`, `.nrw`, `.arw`, `.dng`, `.orf`, `.rw2`, `.raf`, `.pef`, and `.srw`.
  - Integrated optional `PyExifTool` batch metadata extraction and `rawpy` embedded-thumbnail/demosaic decoding with pure-Python binary TIFF/EXIF header fallback when external binaries are absent.
- **Directory-Tree Organization Mode (`photo_organizer/core/organizer.py`):**
  - Chronological folder sorting (`YYYY/MM`, `YYYY/MM/DD`, `YYYY/YYYY-MM-DD`, or `YYYY/CameraModel`) with Copy or Move modes.
  - Collision-safe atomic file placement, dry-run preview table, empty directory cleanup, and full SQLite-backed **Undo** rollback (`file_batches`).
- **Perceptual Similarity Presets & Blur Detection (`photo_organizer/core/blur.py`):**
  - Added Laplacian-variance sharpness scoring (`blur_score`) cached in SQLite (`files.blur_score`) to detect out-of-focus / blurry shots.
  - Added UI similarity presets (*Strict / Burst*, *Balanced*, *Loose*, *Custom*) and one-click **"Keep Sharpest & Highest-Res"** auto-selection in the Similar Photos tab.
- **Automated Test Suite & GitHub CI/CD Workflows (`tests/`, `.github/workflows/`):**
  - Added `pytest` test suite and GitHub Actions pipelines for Ruff lint/format, cross-platform Pytest matrix, CodeQL security analysis, PyInstaller multi-OS Release packaging, and Dependabot.

## [0.1.0] - 2026-12-08

### Added
- **Two-Stage Exact Duplicate Engine:** File size grouping followed by 4 KB partial `BLAKE2b` and full-file `BLAKE2b` cryptographic verification.
- **Perceptual & AI Near-Duplicate Detection:** Classic `dHash` and `pHash` Hamming-distance clustering and optional `CLIP` + `FAISS` semantic similarity.
- **SQLite WAL Cache, Atomic Batch Renamer, Cross-Platform PySide6 UI & Windows Extended Path Safety.**
