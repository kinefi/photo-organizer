# Changelog

All notable changes to **PhotoOrganizer** (`https://github.com/kinefi/photo-organizer`) will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Planned
- Plugin API for custom post-scan hooks.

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
