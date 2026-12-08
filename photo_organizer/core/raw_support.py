import io
import logging
import re
import shutil
from datetime import datetime
from pathlib import Path

from PIL import Image, UnidentifiedImageError

logger = logging.getLogger(__name__)

try:
    import rawpy

    RAWPY_AVAILABLE = True
except ImportError:
    RAWPY_AVAILABLE = False

try:
    import exiftool

    EXIFTOOL_AVAILABLE = shutil.which("exiftool") is not None
except ImportError:
    EXIFTOOL_AVAILABLE = False


RAW_EXTENSIONS = {
    ".cr2",
    ".cr3",
    ".nef",
    ".nrw",
    ".arw",
    ".dng",
    ".orf",
    ".rw2",
    ".raf",
    ".pef",
    ".srw",
}


def is_raw_file(filepath: str | Path) -> bool:
    return Path(filepath).suffix.lower() in RAW_EXTENSIONS


def extract_raw_metadata(filepath: str) -> dict:
    """
    Extract EXIF date, camera model and GPS coordinates from RAW files.
    Order: PyExifTool, then a binary header scan.
    """
    meta = {
        "exif_date": None,
        "camera_model": None,
        "latitude": None,
        "longitude": None,
    }

    if EXIFTOOL_AVAILABLE:
        try:
            with exiftool.ExifToolHelper() as et:
                tags = et.get_tags(
                    filepath,
                    tags=[
                        "EXIF:DateTimeOriginal",
                        "EXIF:CreateDate",
                        "EXIF:Model",
                        "Composite:GPSLatitude",
                        "Composite:GPSLongitude",
                    ],
                )[0]
                raw_date = tags.get("EXIF:DateTimeOriginal") or tags.get("EXIF:CreateDate")
                if raw_date:
                    dt = datetime.strptime(str(raw_date).strip()[:19], "%Y:%m:%d %H:%M:%S")
                    meta["exif_date"] = dt.strftime("%Y-%m-%d_%H-%M-%S")
                model = tags.get("EXIF:Model")
                if model:
                    meta["camera_model"] = _sanitize_model(str(model))
                lat = tags.get("Composite:GPSLatitude")
                lon = tags.get("Composite:GPSLongitude")
                if lat is not None and lon is not None:
                    meta["latitude"] = round(float(lat), 6)
                    meta["longitude"] = round(float(lon), 6)
                if meta["exif_date"] or meta["camera_model"]:
                    return meta
        except (OSError, ValueError, TypeError, IndexError, KeyError, RuntimeError) as exc:
            logger.debug("ExifTool metadata extraction failed for %s: %s", filepath, exc)

    try:
        with open(filepath, "rb") as f:
            header = f.read(262144)
        match = re.search(
            rb"(20\d{2}|19\d{2}):(0[1-9]|1[0-2]):(0[1-9]|[12]\d|3[01]) ([01]\d|2[0-3]):([0-5]\d):([0-5]\d)",
            header,
        )
        if match:
            raw_str = match.group(0).decode("ascii")
            dt = datetime.strptime(raw_str, "%Y:%m:%d %H:%M:%S")
            meta["exif_date"] = dt.strftime("%Y-%m-%d_%H-%M-%S")
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        logger.debug("Binary header scan failed for %s: %s", filepath, exc)

    return meta


def open_raw_preview_image(filepath: str) -> Image.Image | None:
    """
    Return the embedded JPEG preview or a demosaiced PIL image of a RAW file.
    """
    if RAWPY_AVAILABLE:
        rawpy_errors = (
            OSError,
            UnidentifiedImageError,
            ValueError,
            RuntimeError,
            rawpy.LibRawError,
        )
        try:
            with rawpy.imread(filepath) as raw:
                try:
                    thumb = raw.extract_thumb()
                    if thumb.format == rawpy.ThumbFormat.JPEG:
                        return Image.open(io.BytesIO(thumb.data))
                except rawpy_errors as exc:
                    logger.debug("No usable embedded RAW thumbnail in %s: %s", filepath, exc)
                rgb = raw.postprocess(use_camera_wb=True, half_size=True, no_auto_bright=True)
                return Image.fromarray(rgb)
        except rawpy_errors as exc:
            logger.debug("rawpy failed to decode %s: %s", filepath, exc)

    try:
        with open(filepath, "rb") as f:
            data = f.read(8 * 1024 * 1024)
        start = data.find(b"\xff\xd8\xff", 12)
        if start != -1:
            end = data.rfind(b"\xff\xd9")
            if end > start:
                img = Image.open(io.BytesIO(data[start : end + 2]))
                img.load()
                return img
    except (OSError, UnidentifiedImageError, ValueError) as exc:
        logger.debug("Fallback JPEG scan failed for %s: %s", filepath, exc)

    return None


def _sanitize_model(model: str) -> str:
    cleaned = re.sub(r"[^\w\-. ]+", "", model).strip(" .")
    return re.sub(r"\s+", "_", cleaned) or "UnknownCamera"
