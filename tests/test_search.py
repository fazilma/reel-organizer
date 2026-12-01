import json

from reelkb.reels import insert_reel
from reelkb.search import keyword_search


def _card(conn, shortcode: str, title: str, summary: str) -> str:
    rid = insert_reel(conn, shortcode, f"https://www.instagram.com/reel/{shortcode}/")
    conn.execute(
        "INSERT INTO knowledge_cards (reel_id, title, one_line_summary, detailed_summary, "
        "main_topic, content_type, card_json) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (rid, title, summary[:80], summary, "test", "tutorial", json.dumps({})),
    )
    conn.commit()
    return rid


def test_keyword_search_ranks_matches(conn):
    _card(conn, "S1", "Redis Snapshots Explained", "RDB snapshots persist redis data to disk")
    _card(conn, "S2", "Rainwater Harvesting Pit", "charcoal and gravel layers recharge groundwater")

    results = keyword_search(conn, "redis snapshots")
    assert len(results) == 1
    assert results[0]["shortcode"] == "S1"
    assert results[0]["title"] == "Redis Snapshots Explained"

    results = keyword_search(conn, "groundwater recharge")
    assert [r["shortcode"] for r in results] == ["S2"]


def test_blank_and_no_match(conn):
    _card(conn, "S3", "Docker Networking", "bridge networks explained")
    assert keyword_search(conn, "") == []
    assert keyword_search(conn, "quantum knitting") == []


def test_ranking_orders_by_relevance(conn):
    _card(
        conn, "R1", "Kubernetes Basics",
        "an overview of orchestration with a brief mention of docker at the end",
    )
    _card(
        conn, "R2", "Docker Deep Dive: Docker Networking and Docker Compose",
        "docker bridge networks, docker volumes, and docker compose files explained in depth",
    )

    results = keyword_search(conn, "docker")
    assert [r["shortcode"] for r in results] == ["R2", "R1"]
    assert results[0]["rank"] > results[1]["rank"]


def test_fts_index_follows_updates_and_ignores_query_syntax(conn):
    rid = _card(conn, "U1", "Docker Basics", "containers explained")
    conn.execute("UPDATE knowledge_cards SET title = ? WHERE reel_id = ?", ("Redis Basics", rid))
    conn.commit()
    assert keyword_search(conn, "docker") == []
    assert [r["shortcode"] for r in keyword_search(conn, "redis")] == ["U1"]
    # FTS5 operators and quotes in user input must not raise
    assert [r["shortcode"] for r in keyword_search(conn, 'redis AND "basics -x:')] == []
    assert [r["shortcode"] for r in keyword_search(conn, '"redis" (basics)')] == ["U1"]
