[![CI](https://github.com/kinefi/photo-organizer/actions/workflows/ci.yml/badge.svg)](https://github.com/kinefi/photo-organizer/actions/workflows/ci.yml)
[![CodeQL](https://github.com/kinefi/photo-organizer/actions/workflows/codeql.yml/badge.svg)](https://github.com/kinefi/photo-organizer/actions/workflows/codeql.yml)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776ab?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![PySide6](https://img.shields.io/badge/UI-PySide6_Qt6-41cd52?style=flat-square&logo=qt&logoColor=white)](https://doc.qt.io/qtforpython-6/)
[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg?style=flat-square)](LICENSE)

# PhotoOrganizer Pro

A fast, multi-threaded desktop application for deduplicating, grouping visually similar photos, detecting blurry shots, offline GPS reverse-geocoding, non-destructive XMP sidecar tagging, and batch-renaming or organizing image archives. It runs completely offline on Windows, Linux, and macOS, keeping all image analysis and metadata processing local on your machine.

Repository: [https://github.com/kinefi/photo-organizer](https://github.com/kinefi/photo-organizer)

## Features

- Detect exact duplicate files using a two-stage pipeline (file size matching, 4 KB partial `BLAKE2b`, and full `BLAKE2b` hashing).
- Group visually similar photos (burst shots, resized copies, minor edits) via `dHash` and `pHash` Hamming distances with quick presets (*Strict*, *Balanced*, *Loose*, *Custom*).
- Optionally enable AI semantic similarity using `CLIP` (`clip-ViT-B-32`) embeddings and `FAISS` vector indexing.
- Measure image sharpness via Laplacian variance (`blur_score`) and automatically keep the sharpest, highest-resolution shot in burst groups.
- Extract EXIF GPS coordinates and resolve them completely offline into `{country}` and `{city}` tokens for folder trees (`{year}/{country}/{city}`) and file renaming.
- View geotagged photos on an offline, built-in world map and adjust photo clusters by a configurable distance radius.
- Read and write non-destructive Adobe Lightroom / Darktable compatible **`.xmp` sidecar** files (star ratings, reject flags, color labels, and `dc:subject` tags) without altering original image or RAW files.
- Index and preview camera **RAW** formats (`.cr2`, `.cr3`, `.nef`, `.arw`, `.dng`, `.orf`, `.rw2`, `.raf`, `.pef`, `.srw`) via `ExifTool` / `rawpy` or built-in binary TIFF/EXIF header fallback.
- Organize photos into chronological or geographic directory trees in **Move** or **Copy** mode with dry-run preview, companion `.xmp` synchronization, and multi-step **Undo**.
- Move unwanted files safely to the OS Recycle Bin / Trash via `send2trash`.
- Cache hashes, EXIF dates, GPS locations, XMP metadata, sharpness scores, and embeddings in a WAL-enabled SQLite database for near-instant subsequent scans.
- Handle Windows `MAX_PATH` (>260 characters) and UNC network paths seamlessly (`\\?\`).

## Installation

PhotoOrganizer Pro runs natively on **Windows**, **GNU/Linux**, and **macOS**.

### Clone the repository

```bash
git clone https://github.com/kinefi/photo-organizer.git
cd photo-organizer
```

### Linux system dependencies (Ubuntu/Debian, X11)

PySide6 includes Qt, but the X11 platform plugin also requires system libraries:

```bash
sudo apt install libgl1 libegl1 libxkbcommon0 libxkbcommon-x11-0 \
    libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1 libxcb-shape0 libxcb-xkb1
```

### Install dependencies with `uv`

```bash
uv sync
```

Optional feature groups can be installed individually or together:

```bash
# Offline high-resolution reverse geocoding database:
uv sync --extra geo

# RAW camera decoding & ExifTool wrapper:
uv sync --extra raw

# AI semantic similarity (CLIP + FAISS):
uv sync --extra ai

# Install all optional features:
uv sync --all-extras
```

## Running the Desktop Application

- **Standard:** `uv run photo-organizer`
- **Development:** `uv run python -m photo_organizer.main`

## Development, Testing & CI/CD

```bash
uv sync --extra dev
uv run pre-commit install
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

## License

This project is licensed under the Apache License 2.0. See [LICENSE](LICENSE) for details.
