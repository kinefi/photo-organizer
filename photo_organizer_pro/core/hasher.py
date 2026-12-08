import hashlib
from datetime import datetime
from PIL import Image, ImageOps
import imagehash

try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass


SUPPORTED_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff", ".tif", ".heic", ".heif"
}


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
    Windows dosya kilitlemesini önlemek için dosyayı blok içinde açar,
    EXIF tarihini, çözünürlüğü, dHash ve pHash değerlerini çıkarıp hemen kapatır.
    """
    result = {
        "dhash": None,
        "phash": None,
        "exif_date": None,
        "width": 0,
        "height": 0,
    }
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

            transposed = ImageOps.exif_transpose(img)
            result["dhash"] = str(imagehash.dhash(transposed, hash_size=8))
            result["phash"] = str(imagehash.phash(transposed, hash_size=8))
    except Exception:
        pass

    return result
