from reelkb.reels import (
    STATUS_TO_STAGE, get_reel, insert_reel, record_failure,
    set_status, unfinished_reels, update_reel_media,
)


def test_insert_and_get(conn):
    rid = insert_reel(conn, "ABC123", "https://www.instagram.com/reel/ABC123/")
    assert rid is not None
    reel = get_reel(conn, rid)
    assert reel["shortcode"] == "ABC123"
    assert reel["status"] == "queued"


def test_insert_duplicate_returns_none(conn):
    insert_reel(conn, "DUP1", "https://www.instagram.com/reel/DUP1/")
    assert insert_reel(conn, "DUP1", "https://www.instagram.com/reel/DUP1/") is None


def test_status_transitions_and_failure(conn):
    rid = insert_reel(conn, "ST1", "https://www.instagram.com/reel/ST1/")
    set_status(conn, rid, "downloading")
    assert get_reel(conn, rid)["status"] == "downloading"
    record_failure(conn, rid, "boom")
    reel = get_reel(conn, rid)
    assert reel["status"] == "failed"
    assert reel["last_error"] == "boom"
    assert reel["retry_count"] == 1


def test_update_media_and_unfinished(conn):
    rid = insert_reel(conn, "MED1", "https://www.instagram.com/reel/MED1/")
    update_reel_media(conn, rid, caption="hello #redis", hashtags=["redis"])
    assert get_reel(conn, rid)["caption"] == "hello #redis"

    done = insert_reel(conn, "DONE1", "https://www.instagram.com/reel/DONE1/")
    set_status(conn, done, "done")
    ids = {r["shortcode"] for r in unfinished_reels(conn)}
    assert "MED1" in ids and "DONE1" not in ids


def test_status_to_stage_covers_phase1():
    assert STATUS_TO_STAGE["queued"] == "download"
    assert STATUS_TO_STAGE["downloading"] == "download"
    assert STATUS_TO_STAGE["transcribing"] == "transcribe"
    assert STATUS_TO_STAGE["reasoning"] == "reason"
