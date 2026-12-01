import json

STATUS_TO_STAGE = {
    "queued": "download",
    "downloading": "download",
    "transcribing": "transcribe",
    "reasoning": "reason",
}

_MEDIA_FIELDS = {
    "video_path", "thumbnail_path", "caption", "hashtags",
    "creator_username", "posted_at", "duration_seconds", "raw_metadata",
}


def insert_reel(conn, shortcode: str, instagram_url: str) -> str | None:
    row = conn.execute(
        "INSERT INTO reels (shortcode, instagram_url, saved_at) VALUES (?, ?, CURRENT_TIMESTAMP) "
        "ON CONFLICT (shortcode) DO NOTHING RETURNING id",
        (shortcode, instagram_url),
    ).fetchone()
    conn.commit()
    return str(row["id"]) if row else None


def get_reel(conn, reel_id: str) -> dict | None:
    return conn.execute("SELECT * FROM reels WHERE id = ?", (reel_id,)).fetchone()


def set_status(conn, reel_id: str, status: str) -> None:
    conn.execute(
        "UPDATE reels SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (status, reel_id),
    )
    conn.commit()


def record_failure(conn, reel_id: str, error: str) -> None:
    conn.execute(
        "UPDATE reels SET status = 'failed', last_error = ?, "
        "retry_count = retry_count + 1, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (error, reel_id),
    )
    conn.commit()


def update_reel_media(conn, reel_id: str, **fields) -> None:
    unknown = set(fields) - _MEDIA_FIELDS
    if unknown:
        raise ValueError(f"unknown reel fields: {unknown}")
    if not fields:
        return
    if "raw_metadata" in fields and not isinstance(fields["raw_metadata"], str):
        fields["raw_metadata"] = json.dumps(fields["raw_metadata"], default=str)
    cols = ", ".join(f"{k} = ?" for k in fields)
    conn.execute(
        f"UPDATE reels SET {cols}, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (*fields.values(), reel_id),
    )
    conn.commit()


def unfinished_reels(conn) -> list[dict]:
    return conn.execute(
        "SELECT * FROM reels WHERE status NOT IN ('done', 'failed') ORDER BY created_at, rowid"
    ).fetchall()
