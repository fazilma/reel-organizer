def keyword_search(conn, q: str, limit: int = 20) -> list[dict]:
    if not q or not q.strip():
        return []
    return conn.execute(
        "SELECT r.id, r.shortcode, r.instagram_url, kc.title, kc.one_line_summary, "
        "       kc.main_topic, kc.content_type, "
        "       ts_rank_cd(kc.search_vector, query) AS rank "
        "FROM knowledge_cards kc "
        "JOIN reels r ON r.id = kc.reel_id, "
        "     websearch_to_tsquery('english', %s) query "
        "WHERE kc.search_vector @@ query "
        "ORDER BY rank DESC LIMIT %s",
        (q, limit),
    ).fetchall()
