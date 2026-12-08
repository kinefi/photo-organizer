from photo_organizer.core.database import CacheDatabase


def test_upsert_and_cache_hit(temp_db: CacheDatabase):
    temp_db.upsert_file(
        path="/photos/a.jpg",
        size=1024,
        mtime=1700000000.0,
        partial_hash="abcd",
        full_hash="1234",
        dhash="0f0f0f0f0f0f0f0f",
        phash="f0f0f0f0f0f0f0f0",
        exif_date="2026-05-10_14-30-00",
        camera_model="Canon_EOS_R6",
        width=4000,
        height=3000,
        blur_score=185.4,
        is_raw=0,
        latitude=48.2082,
        longitude=16.3738,
        country="Austria",
        city="Vienna",
        xmp_rating=5,
        xmp_label="Green",
        xmp_tags="Vienna,Architecture",
    )

    hit = temp_db.get_cached_file("/photos/a.jpg", 1024, 1700000000.0)
    assert hit is not None
    assert hit["full_hash"] == "1234"
    assert hit["country"] == "Austria"
    assert hit["city"] == "Vienna"
    assert hit["xmp_rating"] == 5

    miss = temp_db.get_cached_file("/photos/a.jpg", 1024, 1700000099.0)
    assert miss is None


def test_file_batch_undo_stack(temp_db: CacheDatabase):
    temp_db.save_file_batch("b1", "rename", [("a.jpg", "b.jpg")])
    temp_db.save_file_batch("b2", "move", [("b.jpg", "2026/05/b.jpg")])

    last = temp_db.pop_last_file_batch()
    assert last == ("move", [("b.jpg", "2026/05/b.jpg")])

    prev = temp_db.pop_last_file_batch()
    assert prev == ("rename", [("a.jpg", "b.jpg")])

    assert temp_db.pop_last_file_batch() is None
