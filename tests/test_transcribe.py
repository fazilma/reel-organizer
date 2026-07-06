from types import SimpleNamespace

from reelkb.pipeline.transcribe import transcribe_stage
from reelkb.reels import insert_reel, update_reel_media


class FakeModel:
    def transcribe(self, path):
        segments = [
            SimpleNamespace(start=0.0, end=2.0, text=" Redis snapshots"),
            SimpleNamespace(start=2.0, end=4.0, text=" explained simply"),
        ]
        return iter(segments), SimpleNamespace(language="en")


def test_transcribe_stage_upserts_transcript(conn, tmp_path, monkeypatch):
    from reelkb.pipeline import transcribe

    video = tmp_path / "video.mp4"
    video.write_bytes(b"fake")
    monkeypatch.setattr(transcribe, "get_model", lambda: FakeModel())
    monkeypatch.setattr(transcribe, "extract_audio", lambda v, w: w.write_bytes(b"wav"))

    rid = insert_reel(conn, "TR1", "https://www.instagram.com/reel/TR1/")
    update_reel_media(conn, rid, video_path=str(video))

    transcribe_stage(conn, rid)
    transcribe_stage(conn, rid)  # idempotent re-run must not raise

    row = conn.execute(
        "SELECT * FROM reel_transcripts WHERE reel_id = %s", (rid,)
    ).fetchone()
    assert row["language"] == "en"
    assert row["full_text"] == "Redis snapshots explained simply"
    assert len(row["segments"]) == 2
