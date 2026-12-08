import hashlib
from datetime import datetime

import imagehash
from PIL import Image, ImageOps

from photo_organizer_pro.core.blur import compute_sharpness_score
from photo_organizer_pro.core.raw_support import (
    RAW_EXTENSIONS,
    _sanitize_model,
    extract_raw_metadata,
    is_raw_file,
    open_raw_preview_image,
)

try:
    from pillow_heif import register_heif_opener

    register_heif_opener()
except ImportError:
    pass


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
    """İlk 4KB kısmi BLAKE2b ve tam dosya BLAKE2b hash değerlerini döndürür."""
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
    Standart ve RAW görsellerden EXIF tarihi, kamera modeli, çözünürlük,
    Laplacian netlik skoru, dHash ve pHash değerlerini çıkarır.
    """
    raw_flag = is_raw_file(filepath)
    result = {
        "dhash": None,
        "phash": None,
        "exif_date": None,
        "camera_model": None,
        "width": 0,
        "height": 0,
        "blur_score": 0.0,
        "is_raw": 1 if raw_flag else 0,
    }

    if raw_flag:
        raw_meta = extract_raw_metadata(filepath)
        result["exif_date"] = raw_meta["exif_date"]
        result["camera_model"] = raw_meta["camera_model"]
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
                raw_date = exif_data.get(36867) or exif_data.get(306)
                if raw_date and isinstance(raw_date, str):
                    cleaned = raw_date.strip().replace("\x00", "")
                    try:
                        dt = datetime.strptime(cleaned, "%Y:%m:%d %H:%M:%S")
                        result["exif_date"] = dt.strftime("%Y-%m-%d_%H-%M-%S")
                    except ValueError:
                        pass

                raw_model = exif_data.get(272)
                if raw_model and isinstance(raw_model, str):
                    result["camera_model"] = _sanitize_model(raw_model.replace("\x00", ""))

            transposed = ImageOps.exif_transpose(img)
            result["dhash"] = str(imagehash.dhash(transposed, hash_size=8))
            result["phash"] = str(imagehash.phash(transposed, hash_size=8))
            result["blur_score"] = compute_sharpness_score(transposed)
    except Exception:
        pass

    return result
