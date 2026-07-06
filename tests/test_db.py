def test_schema_creates_all_tables(conn):
    rows = conn.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema='public'"
    ).fetchall()
    names = {r["table_name"] for r in rows}
    expected = {
        "reels", "reel_transcripts", "reel_ocr_text", "reel_visual_notes",
        "knowledge_cards", "tags", "reel_tags", "embeddings", "concept_edges",
        "collections", "collection_reels", "notes", "chat_messages",
    }
    assert expected <= names


def test_schema_is_idempotent(conn, test_db):
    from reelkb.db import apply_schema
    apply_schema(conn)  # second application must not raise
