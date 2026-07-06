import json
import subprocess
from pathlib import Path

from reelkb.config import WHISPER_MODEL
from reelkb.reels import get_reel

_model = None


def get_model():
    global _model
    if _model is None:
        from faster_whisper import WhisperModel

        _model = WhisperModel(WHISPER_MODEL, compute_type="int8")
    return _model


def extract_audio(video_path: Path, wav_path: Path) -> None:
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(video_path), "-ar", "16000", "-ac", "1", "-vn", str(wav_path)],
        check=True,
        capture_output=True,
    )


def transcribe_stage(conn, reel_id: str) -> None:
    reel = get_reel(conn, reel_id)
    video = Path(reel["video_path"])
    wav = video.with_suffix(".wav")
    try:
        extract_audio(video, wav)
        segments_iter, info = get_model().transcribe(str(wav))
        segs = [
            {"start": s.start, "end": s.end, "text": s.text.strip()}
            for s in segments_iter
        ]
        full_text = " ".join(s["text"] for s in segs)
        conn.execute(
            "INSERT INTO reel_transcripts (reel_id, language, full_text, segments) "
            "VALUES (%s, %s, %s, %s) "
            "ON CONFLICT (reel_id) DO UPDATE SET "
            "language = EXCLUDED.language, full_text = EXCLUDED.full_text, "
            "segments = EXCLUDED.segments",
            (reel_id, info.language, full_text, json.dumps(segs)),
        )
        conn.commit()
    finally:
        wav.unlink(missing_ok=True)
