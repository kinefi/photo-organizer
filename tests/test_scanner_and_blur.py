from pathlib import Path
from PIL import Image, ImageFilter

from photo_organizer_pro.core.blur import compute_sharpness_score
from photo_organizer_pro.core.database import CacheDatabase
from photo_organizer_pro.core.scanner import PhotoScanner


def test_sharpness_score_distinguishes_blur():
    sharp = Image.new("L", (256, 256), 0)
    for x in range(0, 256, 8):
        for y in range(0, 256, 8):
            if (x + y) % 16 == 0:
                sharp.paste(255, (x, y, x + 4, y + 4))

    blurry = sharp.filter(ImageFilter.GaussianBlur(radius=6))

    sharp_score = compute_sharpness_score(sharp)
    blurry_score = compute_sharpness_score(blurry)

    assert sharp_score > 100.0
    assert blurry_score < 20.0
    assert sharp_score > blurry_score


def test_scanner_detects_exact_similar_and_blurry(temp_db: CacheDatabase, sample_photo_dir: Path):
    scanner = PhotoScanner(temp_db)
    results = scanner.scan_folder(
        folder=str(sample_photo_dir),
        similarity_threshold=8,
        use_ai=False,
        blur_threshold=45.0,
    )

    assert results["cancelled"] is False
    assert results["total_scanned"] == 5

    # 1. Birebir kopya grubu: img_orig.jpg ve img_exact_copy.jpg
    exact = results["exact_duplicates"]
    assert len(exact) == 1
    exact_names = {Path(r["path"]).name for r in exact[0]}
    assert exact_names == {"img_orig.jpg", "img_exact_copy.jpg"}

    # 2. Benzer grubu: img_orig.jpg (temsilci) ile img_similar_resized.jpg
    similar = results["similar_groups"]
    assert len(similar) >= 1
    similar_names = {Path(r["path"]).name for g in similar for r in g}
    assert "img_similar_resized.jpg" in similar_names

    # 3. Bulanık tespiti: img_blurry.jpg tespit edilmeli
    blurry_names = {Path(r["path"]).name for r in results["blurry_records"]}
    assert "img_blurry.jpg" in blurry_names
    assert "img_orig.jpg" not in blurry_names
