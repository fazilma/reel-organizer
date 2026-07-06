import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from reelkb.config import DATA_DIR
from reelkb.reels import get_reel, update_reel_media

ALLOWED_HOSTS = {"instagram.com", "www.instagram.com"}
VIDEO_EXTS = {".mp4", ".mkv", ".webm", ".mov"}
HASHTAG_RE = re.compile(r"#(\w+)")


def validate_instagram_url(url: str) -> None:
    host = urlparse(url).hostname
    if host not in ALLOWED_HOSTS:
        raise ValueError(f"refusing to download non-Instagram URL: {url}")


def extract_hashtags(caption: str | None) -> list[str]:
    if not caption:
        return []
    return [h.lower() for h in HASHTAG_RE.findall(caption)]


def _fetch_with_ytdlp(url: str, dest: Path) -> dict:
    import yt_dlp

    dest.mkdir(parents=True, exist_ok=True)
    opts = {
        "outtmpl": str(dest / "video.%(ext)s"),
        "writethumbnail": True,
        "quiet": True,
        "noplaylist": True,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        return ydl.extract_info(url, download=True)


def download_stage(conn, reel_id: str) -> None:
    reel = get_reel(conn, reel_id)
    validate_instagram_url(reel["instagram_url"])
    dest = Path(DATA_DIR) / "reels" / reel["shortcode"]
    info = _fetch_with_ytdlp(reel["instagram_url"], dest)

    video = next((p for p in sorted(dest.glob("video.*")) if p.suffix in VIDEO_EXTS), None)
    if video is None:
        raise RuntimeError(f"yt-dlp produced no video file in {dest}")
    thumb = next(
        (p for p in sorted(dest.glob("video.*")) if p.suffix in {".jpg", ".jpeg", ".webp", ".png"}),
        None,
    )
    caption = info.get("description")
    ts = info.get("timestamp")

    update_reel_media(
        conn,
        reel_id,
        video_path=str(video),
        thumbnail_path=str(thumb) if thumb else None,
        caption=caption,
        hashtags=extract_hashtags(caption),
        creator_username=info.get("uploader"),
        posted_at=datetime.fromtimestamp(ts, tz=timezone.utc) if ts else None,
        duration_seconds=info.get("duration"),
        raw_metadata={k: info.get(k) for k in ("id", "title", "uploader", "duration", "timestamp", "view_count", "like_count")},
    )
