from reelkb.pipeline.reason import reason_stage
from reelkb.reels import insert_reel, update_reel_media

FAKE_CARD = {
    "title": "Redis Snapshots Explained",
    "one_line_summary": "How RDB snapshots persist Redis data.",
    "detailed_summary": "The creator walks through RDB snapshotting and fork().",
    "main_topic": "Redis persistence",
    "content_type": "tutorial",
    "tags": ["redis", "Databases", "redis"],
}


def _seed_reel(conn, shortcode: str) -> str:
    rid = insert_reel(conn, shortcode, f"https://www.instagram.com/reel/{shortcode}/")
    update_reel_media(conn, rid, caption="redis tips #redis")
    conn.execute(
        "INSERT INTO reel_transcripts (reel_id, full_text) VALUES (%s, %s)",
        (rid, "today we cover redis snapshots"),
    )
    conn.commit()
    return rid


def test_reason_stage_saves_card_and_tags(conn, monkeypatch):
    from reelkb.pipeline import reason

    monkeypatch.setattr(reason, "chat_json", lambda prompt, schema, model=None: FAKE_CARD)
    rid = _seed_reel(conn, "RS1")

    reason_stage(conn, rid)

    card = conn.execute(
        "SELECT * FROM knowledge_cards WHERE reel_id = %s", (rid,)
    ).fetchone()
    assert card["title"] == "Redis Snapshots Explained"
    assert card["content_type"] == "tutorial"
    assert card["card_json"]["tags"] == FAKE_CARD["tags"]

    tag_names = {
        r["name"]
        for r in conn.execute(
            "SELECT t.name FROM tags t JOIN reel_tags rt ON rt.tag_id = t.id "
            "WHERE rt.reel_id = %s",
            (rid,),
        ).fetchall()
    }
    assert tag_names == {"redis", "databases"}  # lowercased, deduped


def test_reason_stage_is_idempotent(conn, monkeypatch):
    from reelkb.pipeline import reason

    monkeypatch.setattr(reason, "chat_json", lambda prompt, schema, model=None: FAKE_CARD)
    rid = _seed_reel(conn, "RS2")
    reason_stage(conn, rid)
    reason_stage(conn, rid)  # must not raise on conflict
    n = conn.execute(
        "SELECT count(*) AS n FROM knowledge_cards WHERE reel_id = %s", (rid,)
    ).fetchone()["n"]
    assert n == 1
