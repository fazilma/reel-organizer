"""Seed a synthetic reel for end-to-end pipeline testing without Instagram.

Run: python -m reelkb.seed
"""
import subprocess
import uuid

from reelkb.config import DATA_DIR
from reelkb.db import get_conn
from reelkb.pipeline.queue import enqueue_stage
from reelkb.reels import insert_reel, update_reel_media


def make_sample_video(dest_dir) -> str:
    dest_dir.mkdir(parents=True, exist_ok=True)
    out = dest_dir / "video.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=5",
            "-f", "lavfi", "-i", "color=c=blue:s=320x240:d=5",
            "-shortest", str(out),
        ],
        check=True,
        capture_output=True,
    )
    return str(out)


def main() -> None:
    shortcode = f"SEED{uuid.uuid4().hex[:8]}"
    conn = get_conn()
    rid = insert_reel(conn, shortcode, f"https://www.instagram.com/reel/{shortcode}/")
    video = make_sample_video(DATA_DIR / "reels" / shortcode)
    update_reel_media(
        conn, rid,
        video_path=video,
        caption="Seed reel: redis snapshots explained #redis #databases",
        hashtags=["redis", "databases"],
        creator_username="seed_bot",
    )
    enqueue_stage("transcribe", rid)
    conn.close()
    print(f"seeded {shortcode} ({rid}) — start a worker: make worker")


if __name__ == "__main__":
    main()
