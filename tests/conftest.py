from pathlib import Path
import pytest
from PIL import Image, ImageDraw, ImageFilter

from photo_organizer_pro.core.database import CacheDatabase


@pytest.fixture
def temp_db(tmp_path: Path) -> CacheDatabase:
    return CacheDatabase(tmp_path / "test_cache.db")


@pytest.fixture
def sample_photo_dir(tmp_path: Path) -> Path:
    """
    Testler için sentetik fotoğraf arşivi oluşturur:
    - img_orig.jpg ve img_exact_copy.jpg (birebir aynı baytlar)
    - img_similar_resized.jpg (aynı sahnenin küçültülmüş/hafif değiştirilmiş kopyası)
    - img_blurry.jpg (GaussianBlur uygulanmış bulanık fotoğraf)
    - img_distinct.png (tamamen farklı sahne)
    """
    photos = tmp_path / "photos"
    photos.mkdir()

    # Yüksek kontrastlı geometrik desen (net fotoğraf)
    base = Image.new("RGB", (400, 400), color=(25, 45, 90))
    draw = ImageDraw.Draw(base)
    for step in range(20, 380, 30):
        draw.rectangle([step, step, 400 - step, 400 - step], outline=(240, 200, 40), width=3)
    draw.line([(0, 0), (400, 400)], fill=(255, 255, 255), width=4)

    orig_path = photos / "img_orig.jpg"
    base.save(orig_path, format="JPEG", quality=95)

    # Birebir kopya (byte-for-byte identical)
    copy_path = photos / "img_exact_copy.jpg"
    copy_path.write_bytes(orig_path.read_bytes())

    # Görsel olarak benzer (boyutlandırılmış)
    similar_img = base.resize((200, 200), Image.Resampling.LANCZOS)
    similar_img.save(photos / "img_similar_resized.jpg", format="JPEG", quality=85)

    # Bulanık (out-of-focus) versiyon
    blurry_img = base.filter(ImageFilter.GaussianBlur(radius=12))
    blurry_img.save(photos / "img_blurry.jpg", format="JPEG", quality=90)

    # Tamamen farklı görsel
    distinct = Image.new("RGB", (300, 300), color=(220, 60, 60))
    d2 = ImageDraw.Draw(distinct)
    d2.ellipse([40, 40, 260, 260], fill=(30, 180, 90))
    distinct.save(photos / "img_distinct.png", format="PNG")

    return photos
