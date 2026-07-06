from pathlib import Path

import pytest

from reelkb.pipeline.download import (
    download_stage, extract_hashtags, validate_instagram_url,
)
from reelkb.reels import get_reel, insert_reel


def test_validate_rejects_non_instagram():
    with pytest.raises(ValueError):
        validate_instagram_url("https://evil.example.com/reel/X/")
    with pytest.raises(ValueError):
        validate_instagram_url("http://169.254.169.254/latest/meta-data")
    validate_instagram_url("https://www.instagram.com/reel/ABC/")  # no raise
    validate_instagram_url("https://instagram.com/reel/ABC/")  # no raise


def test_extract_hashtags():
    assert extract_hashtags("Redis tips #redis #Caching!") == ["redis", "caching"]
    assert extract_hashtags(None) == []


def test_download_stage_persists_metadata(conn, tmp_path, monkeypatch):
    from reelkb.pipeline import download

    monkeypatch.setattr(download, "DATA_DIR", tmp_path)

    def fake_fetch(url, dest: Path):
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "video.mp4").write_bytes(b"fake")
        return {
            "description": "Great redis tricks #redis",
            "uploader": "techguy",
            "timestamp": 1700000000,
            "duration": 42.5,
        }

    monkeypatch.setattr(download, "_fetch_with_ytdlp", fake_fetch)

    rid = insert_reel(conn, "DL1", "https://www.instagram.com/reel/DL1/")
    download_stage(conn, rid)

    reel = get_reel(conn, rid)
    assert reel["video_path"].endswith("DL1/video.mp4")
    assert reel["caption"] == "Great redis tricks #redis"
    assert reel["hashtags"] == ["redis"]
    assert reel["creator_username"] == "techguy"
    assert float(reel["duration_seconds"]) == 42.5
    assert reel["posted_at"] is not None
