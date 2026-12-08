import hashlib
import logging
from contextlib import suppress
from datetime import datetime

import imagehash
from PIL import Image, ImageOps, UnidentifiedImageError

from photo_organizer.core.blur import compute_sharpness_score
from photo_organizer.core.geolocation import parse_exif_gps_ifd, reverse_geocode_offline
from photo_organizer.core.raw_support import (
    RAW_EXTENSIONS,
    _sanitize_model,
    extract_raw_metadata,
    is_raw_file,
    open_raw_preview_image,
)
from photo_organizer.core.xmp_sidecar import read_xmp_sidecar

logger = logging.getLogger(__name__)

with suppress(ImportError):
    from pillow_heif import register_heif_opener

    register_heif_opener()


STANDARD_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".webp",
    ".bmp",
    ".tiff",
    ".tif",
    ".heic",
    ".heif",
}

SUPPORTED_EXTENSIONS = STANDARD_EXTENSIONS | RAW_EXTENSIONS


def compute_hashes(filepath: str, chunk_size: int = 4096) -> tuple[str, str]:
    """Return the BLAKE2b hashes of the first 4 KB and of the whole file."""
    h_partial = hashlib.blake2b(digest_size=16)
    h_full = hashlib.blake2b(digest_size=16)

    with open(filepath, "rb") as f:
        first_chunk = f.read(chunk_size)
        h_partial.update(first_chunk)
        h_full.update(first_chunk)

        while chunk := f.read(65536):
            h_full.update(chunk)

    return h_partial.hexdigest(), h_full.hexdigest()


def extract_image_features(filepath: str) -> dict:
    """
    Extract EXIF date, camera model, GPS location (country/city), XMP sidecar data,
    resolution, Laplacian sharpness, dHash and pHash from standard and RAW images.
    """
    raw_flag = is_raw_file(filepath)
    xmp_meta = read_xmp_sidecar(filepath)

    result = {
        "dhash": None,
        "phash": None,
        "exif_date": None,
        "camera_model": None,
        "width": 0,
        "height": 0,
        "blur_score": 0.0,
        "is_raw": 1 if raw_flag else 0,
        "latitude": None,
        "longitude": None,
        "country": "UnknownCountry",
        "city": "UnknownCity",
        "xmp_rating": xmp_meta["rating"],
        "xmp_label": xmp_meta["label"],
        "xmp_tags": ",".join(xmp_meta["tags"]),
    }

    if raw_flag:
        raw_meta = extract_raw_metadata(filepath)
        result["exif_date"] = raw_meta["exif_date"]
        result["camera_model"] = raw_meta["camera_model"]
        result["latitude"] = raw_meta["latitude"]
        result["longitude"] = raw_meta["longitude"]
        result["country"], result["city"] = reverse_geocode_offline(
            raw_meta["latitude"], raw_meta["longitude"]
        )
        preview_img = open_raw_preview_image(filepath)
        if preview_img is not None:
            try:
                result["width"], result["height"] = preview_img.size
                transposed = ImageOps.exif_transpose(preview_img)
                result["dhash"] = str(imagehash.dhash(transposed, hash_size=8))
                result["phash"] = str(imagehash.phash(transposed, hash_size=8))
                result["blur_score"] = compute_sharpness_score(transposed)
            finally:
                preview_img.close()
        return result

    try:
        with Image.open(filepath) as img:
            result["width"], result["height"] = img.size

            exif_data = img.getexif()
            if exif_data:
                # DateTimeOriginal normally lives in the Exif sub-IFD (0x8769).
                raw_date = (
                    exif_data.get_ifd(0x8769).get(36867)
                    or exif_data.get(36867)
                    or exif_data.get(306)
                )
                if raw_date and isinstance(raw_date, str):
                    cleaned = raw_date.strip().replace("\x00", "")
                    try:
                        dt = datetime.strptime(cleaned, "%Y:%m:%d %H:%M:%S")
                        result["exif_date"] = dt.strftime("%Y-%m-%d_%H-%M-%S")
                    except ValueError:
                        logger.debug("Unparseable EXIF date %r in %s", cleaned, filepath)

                raw_model = exif_data.get(272)
                if raw_model and isinstance(raw_model, str):
                    result["camera_model"] = _sanitize_model(raw_model.replace("\x00", ""))

                try:
                    gps_ifd = exif_data.get_ifd(0x8825)
                    lat, lon = parse_exif_gps_ifd(gps_ifd)
                    if lat is not None and lon is not None:
                        result["latitude"] = lat
                        result["longitude"] = lon
                        result["country"], result["city"] = reverse_geocode_offline(lat, lon)
                except (KeyError, ValueError, TypeError, AttributeError) as exc:
                    logger.debug("Failed to parse GPS EXIF data for %s: %s", filepath, exc)

            transposed = ImageOps.exif_transpose(img)
            result["width"], result["height"] = transposed.size
            result["dhash"] = str(imagehash.dhash(transposed, hash_size=8))
            result["phash"] = str(imagehash.phash(transposed, hash_size=8))
            result["blur_score"] = compute_sharpness_score(transposed)
    except (OSError, UnidentifiedImageError, ValueError) as exc:
        logger.warning("Could not extract features from %s: %s", filepath, exc)

    return result
