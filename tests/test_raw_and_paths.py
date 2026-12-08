import io
from PIL import Image
from photo_organizer_pro.core.raw_support import is_raw_file, open_raw_preview_image, extract_raw_metadata
from photo_organizer_pro.utils.win_paths import to_extended_path, from_extended_path


def test_raw_extension_detection():
    assert is_raw_file("IMG_1234.CR2") is True
    assert is_raw_file("DSC_0001.NEF") is True
    assert is_raw_file("photo.arw") is True
    assert is_raw_file("photo.dng") is True
    assert is_raw_file("photo.jpg") is False


def test_raw_embedded_jpeg_and_exif_fallback(tmp_path):
    """Harici rawpy/exiftool olmasa bile gömülü JPEG ve EXIF tarihinin okunduğunu doğrular."""
    buf = io.BytesIO()
    Image.new("RGB", (120, 80), color=(40, 120, 200)).save(buf, format="JPEG")
    jpeg_bytes = buf.getvalue()

    fake_raw = tmp_path / "sample.cr2"
    fake_header = b"II*\x00\x08\x00\x00\x00Make\x00Canon\x00DateTimeOriginal\x002026:11:04 16:45:12\x00"
    fake_raw.write_bytes(fake_header + jpeg_bytes)

    meta = extract_raw_metadata(str(fake_raw))
    assert meta["exif_date"] == "2026-11-04_16-45-12"

    preview = open_raw_preview_image(str(fake_raw))
    assert preview is not None
    assert preview.size == (120, 80)
    preview.close()


def test_extended_path_roundtrip():
    clean = from_extended_path("\\\\?\\C:\\Users\\Test\\photo.jpg")
    assert clean == "C:\\Users\\Test\\photo.jpg"
    unc = from_extended_path("\\\\?\\UNC\\server\\share\\photo.jpg")
    assert unc == "\\\\server\\share\\photo.jpg"
    assert isinstance(to_extended_path("photo.jpg"), str)
