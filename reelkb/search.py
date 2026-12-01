import re


def keyword_search(conn, q: str, limit: int = 20) -> list[dict]:
    # Quote each word so user input can't trigger FTS5 query syntax (AND/OR/NOT, quotes, -, :).
    terms = re.findall(r"\w+", q or "")
    if not terms:
        return []
    return conn.execute(
        "SELECT r.id, r.shortcode, r.instagram_url, kc.title, kc.one_line_summary, "
        "       kc.main_topic, kc.content_type, -bm25(knowledge_cards_fts) AS rank "
        "FROM knowledge_cards_fts "
        "JOIN knowledge_cards kc ON kc.reel_id = knowledge_cards_fts.reel_id "
        "JOIN reels r ON r.id = kc.reel_id "
        "WHERE knowledge_cards_fts MATCH ? "
        "ORDER BY rank DESC LIMIT ?",
        (" ".join(f'"{t}"' for t in terms), limit),
    ).fetchall()
