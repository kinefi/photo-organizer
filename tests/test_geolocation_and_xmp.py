from pathlib import Path

from PIL import Image
from PIL.TiffImagePlugin import IFDRational

from photo_organizer.core.database import CacheDatabase
from photo_organizer.core.geolocation import (
    cluster_geotagged_records,
    parse_exif_gps_ifd,
    reverse_geocode_offline,
)
from photo_organizer.core.hasher import extract_image_features
from photo_organizer.core.organizer import DirectoryOrganizer
from photo_organizer.core.xmp_sidecar import (
    get_xmp_sidecar_path,
    read_xmp_sidecar,
    write_xmp_sidecar,
)


def test_offline_reverse_geocoding():
    country, city = reverse_geocode_offline(48.2082, 16.3738)
    assert city == "Vienna"

    country_tr, city_tr = reverse_geocode_offline(41.0082, 28.9784)
    assert city_tr == "Istanbul"

    unk_c, unk_city = reverse_geocode_offline(0.0, 0.0)
    assert unk_c == "UnknownCountry"
    assert unk_city == "UnknownCity"


def test_geotagged_record_clustering():
    records = [
        {"path": "vienna-1.jpg", "latitude": 48.2082, "longitude": 16.3738},
        {"path": "vienna-2.jpg", "latitude": 48.2100, "longitude": 16.3750},
        {"path": "istanbul.jpg", "latitude": 41.0082, "longitude": 28.9784},
        {"path": "gps-missing.jpg", "latitude": None, "longitude": None},
    ]

    clusters = cluster_geotagged_records(records, radius_km=75.0)

    assert len(clusters) == 2
    assert sorted(len(cluster["records"]) for cluster in clusters) == [1, 2]


def test_exif_gps_extraction_from_jpeg(tmp_path: Path):
    img = Image.new("RGB", (64, 64), color=(10, 20, 30))
    exif = Image.Exif()
    # GPS IFD pointer (0x8825)
    exif[0x8825] = {
        1: "N",
        2: (IFDRational(41), IFDRational(0), IFDRational(29, 1)),
        3: "E",
        4: (IFDRational(28), IFDRational(58), IFDRational(42)),
    }
    photo = tmp_path / "bosphorus.jpg"
    img.save(photo, format="JPEG", exif=exif.tobytes())

    with Image.open(photo) as saved_img:
        lat, lon = parse_exif_gps_ifd(saved_img.getexif().get_ifd(0x8825))
    assert lat is not None and abs(lat - 41.008) < 0.01
    assert lon is not None and abs(lon - 28.978) < 0.01

    feats = extract_image_features(str(photo))
    assert feats["city"] == "Istanbul"


def test_xmp_sidecar_write_read_and_move_with_organizer(temp_db: CacheDatabase, tmp_path: Path):
    src_dir = tmp_path / "shoot"
    src_dir.mkdir()
    raw_file = src_dir / "IMG_9001.CR2"
    raw_file.write_bytes(b"fake_raw_payload")

    xmp_path = write_xmp_sidecar(
        raw_file,
        rating=5,
        label="Green",
        tags=["Vienna", "GoldenHour"],
    )
    assert xmp_path.exists()

    parsed = read_xmp_sidecar(raw_file)
    assert parsed["rating"] == 5
    assert parsed["label"] == "Green"
    assert parsed["tags"] == ["Vienna", "GoldenHour"]

    # Organizer taşıma işleminde .xmp yan dosyasını da birlikte taşımalı
    target_root = tmp_path / "organized"
    records = [
        {
            "path": str(raw_file),
            "mtime": 1700000000.0,
            "exif_date": "2026-12-08_13-30-00",
            "camera_model": "Canon_EOS_R5",
            "country": "Austria",
            "city": "Vienna",
            "is_raw": 1,
        }
    ]
    organizer = DirectoryOrganizer(temp_db)
    plan = organizer.generate_plan(
        records, str(target_root), scheme_template="{year}/{country}/{city}"
    )
    moved, errors = organizer.execute_plan(plan, mode="move", remove_empty_dirs=True)
    assert errors == []
    assert moved == 2  # Hem .CR2 hem .xmp taşındı

    dest_raw = target_root / "2026" / "Austria" / "Vienna" / "IMG_9001.CR2"
    dest_xmp = get_xmp_sidecar_path(dest_raw)
    assert dest_raw.exists()
    assert dest_xmp.exists()
